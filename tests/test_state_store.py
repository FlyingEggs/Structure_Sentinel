"""状态落盘：`data/state/<instrument>.json` 的唯一读写边界。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from structure_sentinel.models.contracts import (
    PortfolioParams,
    PortfolioState,
    TradeState,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.state_store import (
    EMPTY_STATE,
    load_portfolio_params,
    load_portfolio_state,
    load_state,
    save_portfolio_state,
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


def test_legacy_state_without_decision_id_is_readable(tmp_path: Path) -> None:
    """卡 6c：旧 state.json（无 last_decision_id）必须仍可读，否则升级即数据丢失。"""
    target = tmp_path / "btc.json"
    target.write_text(
        '{"trades_today": 1, "consecutive_losses": 0, '
        '"cooldown_until": null, "updated_at": null}',
        encoding="utf-8",
    )

    state = load_state(target)

    assert state.trades_today == 1
    assert state.last_decision_id is None


def test_invalid_utf8_is_reported_as_validation_error(tmp_path: Path) -> None:
    """卡 6d：非法 UTF-8 字节抛的是 UnicodeDecodeError，必须收敛成结构化错误。"""
    target = tmp_path / "btc.json"
    target.write_bytes(b"\xff")

    with pytest.raises(SnapshotValidationError) as error:
        load_state(target)

    assert error.value.field == "state"
    assert "UTF-8" in error.value.detail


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


# —— 卡 4-11：组合参数与组合快照 ——

PARAMS = {
    "max_total_risk_pct": 0.06,
    "max_single_instrument_pct": 0.1,
    "max_correlated_pct": 0.15,
    "correlation_zero_multiplier": 0.5,
    "max_open_positions": 4,
}


def test_portfolio_params_load_from_repo(project_root: Path) -> None:
    """仓库里的 data/portfolio.json 必须能读成默认参数（防止文件与代码漂移）。"""
    params = load_portfolio_params(project_root / "data" / "portfolio.json")

    assert params == PortfolioParams()


def test_portfolio_state_round_trip(tmp_path: Path) -> None:
    """组合快照写出去再读回来必须逐字段相等。"""
    state = PortfolioState(
        open_risks=(("BTCUSDT", 0.02), ("RB", 0.01)),
        correlation_group={"BTCUSDT": "crypto", "ETHUSDT": "crypto"},
        correlation_zero=True,
    )

    save_portfolio_state(tmp_path, state)

    assert load_portfolio_state(tmp_path) == state


def test_missing_portfolio_state_is_empty(tmp_path: Path) -> None:
    """没有快照文件时返回空态（不阻断启动）。"""
    assert load_portfolio_state(tmp_path) == PortfolioState()


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ("not-json", "portfolio.state"),
        ("[]", "portfolio.state"),
        ({"open_risks": [], "correlation_group": {}}, "portfolio.state"),
        (
            {
                "open_risks": [],
                "correlation_group": {},
                "correlation_zero": False,
                "x": 1,
            },
            "portfolio.state.x",
        ),
        (
            {
                "open_risks": {"a": 1},
                "correlation_group": {},
                "correlation_zero": False,
            },
            "portfolio.state.open_risks",
        ),
        (
            {
                "open_risks": [["a"]],
                "correlation_group": {},
                "correlation_zero": False,
            },
            "portfolio.state.open_risks[0]",
        ),
        (
            {
                "open_risks": [["", 0.1]],
                "correlation_group": {},
                "correlation_zero": False,
            },
            "portfolio.state.open_risks[0]",
        ),
        (
            {
                "open_risks": [["a", -0.1]],
                "correlation_group": {},
                "correlation_zero": False,
            },
            "portfolio.state.open_risks[0]",
        ),
        (
            {"open_risks": [], "correlation_group": [], "correlation_zero": False},
            "portfolio.state.correlation_group",
        ),
        (
            {
                "open_risks": [],
                "correlation_group": {"a": ""},
                "correlation_zero": False,
            },
            "portfolio.state.correlation_group",
        ),
        (
            {
                "open_risks": [],
                "correlation_group": {},
                "correlation_zero": "yes",
            },
            "portfolio.state.correlation_zero",
        ),
    ],
)
def test_bad_portfolio_state_is_rejected(
    tmp_path: Path, payload: object, field: str
) -> None:
    """坏快照必须报错并指出字段路径（组合状态失真比报错更危险）。"""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    (tmp_path / "portfolio.json").write_text(text, encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_portfolio_state(tmp_path)

    assert error.value.field == field


def test_missing_portfolio_params_file_is_rejected(tmp_path: Path) -> None:
    """参数文件缺失要报错（不许悄悄用默认值）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_portfolio_params(tmp_path / "nope.json")

    assert error.value.field == "portfolio.path"


def test_broken_portfolio_params_json_is_rejected(tmp_path: Path) -> None:
    """参数文件 JSON 损坏要报错并给出行号。"""
    path = tmp_path / "portfolio.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_portfolio_params(path)

    assert error.value.field == "portfolio"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"max_total_risk_pct": 0.06}, "portfolio"),
        ({**PARAMS, "extra": 1}, "portfolio.extra"),
        ({**PARAMS, "max_total_risk_pct": "x"}, "portfolio.max_total_risk_pct"),
        ({**PARAMS, "max_correlated_pct": -0.1}, "portfolio.max_correlated_pct"),
        ({**PARAMS, "max_open_positions": 1.5}, "portfolio.max_open_positions"),
        ({**PARAMS, "max_open_positions": -1}, "portfolio.max_open_positions"),
    ],
)
def test_bad_portfolio_params_are_rejected(
    tmp_path: Path, payload: object, field: str
) -> None:
    """参数坏掉必须报错（不许悄悄用默认值兜底）。"""
    path = tmp_path / "portfolio.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_portfolio_params(path)

    assert error.value.field == field
