"""接口层：CLI 参数、输出格式与错误返回码。"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pytest

from structure_sentinel.api import cli
from structure_sentinel.api.cli import (
    DEFAULT_SNAPSHOT,
    EXIT_DATA_SOURCE_ERROR,
    EXIT_INPUT_ERROR,
    EXIT_OK,
    EXIT_REJECTED,
    _build_parser,
    main,
)
from structure_sentinel.app import DecisionRequest
from structure_sentinel.models.analysis import DecisionView
from structure_sentinel.models.contracts import GateStatus
from structure_sentinel.services import DataSourceError, SnapshotValidationError
from structure_sentinel.services.adapters import available_instruments
from structure_sentinel.services.panel import build_panel, render_json, render_text
from structure_sentinel.services.snapshot_io import load_snapshot

FIXED_AS_OF = "2025-12-10T20:30:00Z"


def test_cli_text_format_default(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """默认输出人读文本面板。"""
    code = main(["--snapshot", str(sample_snapshot_path)])

    assert code == 0
    assert "观察窗口已打开" in capsys.readouterr().out


def test_cli_json_format(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--format json 输出可解析的结构化面板。"""
    code = main(["--snapshot", str(sample_snapshot_path), "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["price"] == pytest.approx(48_400.0)
    assert payload["flow"]["label"] == "repayment"


def test_cli_threshold_override(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--threshold 可覆盖阈值并影响告警。"""
    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--format",
            "json",
            "--threshold",
            "zone_window_pct=0.05",
        ]
    )

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["odds"]["alerts"] == []


def test_cli_invalid_snapshot_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """坏快照返回码 2，并且不抛出调用栈。"""
    path = tmp_path / "broken.json"
    path.write_text("{not-json", encoding="utf-8")

    code = main(["--snapshot", str(path)])

    assert code == EXIT_INPUT_ERROR
    assert "快照" in capsys.readouterr().err


def test_cli_unknown_threshold_returns_two(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """未知阈值键返回码 2。"""
    code = main(["--snapshot", str(sample_snapshot_path), "--threshold", "nope=1.0"])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err


def test_cli_missing_snapshot_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """快照文件不存在时同样返回 2。"""
    code = main(["--snapshot", str(tmp_path / "absent.json")])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err


def test_cli_live_without_api_key_returns_two(
    sample_snapshot_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没有 API key 时加密 live 必须直接拒绝，不能悄悄退回离线数据（默认品种 btc）。"""
    monkeypatch.delenv("COINGLASS_API_KEY", raising=False)

    code = main(["--snapshot", str(sample_snapshot_path), "--source", "live"])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == (
        "缺少环境变量 COINGLASS_API_KEY，无法使用 --source live\n"
    )


def test_cli_live_without_key_allows_non_crypto_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 8-12：非加密 live（nvda）不需要 COINGLASS key，--plan 直接放行。"""
    captured: list[DecisionRequest] = []

    def _spy(request: DecisionRequest) -> DecisionView:
        captured.append(request)
        return _view()

    monkeypatch.setattr(cli, "run_decision", _spy)
    monkeypatch.delenv(cli.API_KEY_ENV, raising=False)

    code = main(["--plan", "--instrument", "nvda", "--source", "live"])

    assert code == EXIT_OK
    assert captured == [
        DecisionRequest(
            snapshot_path=DEFAULT_SNAPSHOT,
            source="live",
            instrument="nvda",
            api_key=None,
        )
    ]


def test_cli_live_without_key_still_requires_key_for_eth_plan(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """加密品种（eth）走 live 仍必须有 COINGLASS key（文案与退出码不变）。"""
    monkeypatch.delenv(cli.API_KEY_ENV, raising=False)

    code = main(["--plan", "--instrument", "eth", "--source", "live"])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == (
        "缺少环境变量 COINGLASS_API_KEY，无法使用 --source live\n"
    )


def test_cli_live_without_key_allows_non_crypto_panel(
    sample_snapshot_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """面板 live 非加密不要求 key：collect_snapshot 收到 api_key=None 且正常渲染。"""
    calls: list[dict[str, object]] = []
    snapshot = load_snapshot(sample_snapshot_path)

    def _spy(**kwargs: object) -> object:
        calls.append(dict(kwargs))
        return snapshot

    monkeypatch.setattr(cli, "collect_snapshot", _spy)
    monkeypatch.delenv(cli.API_KEY_ENV, raising=False)

    code = main(["--instrument", "nvda", "--source", "live"])

    assert code == EXIT_OK
    assert calls == [
        {
            "snapshot_path": DEFAULT_SNAPSHOT,
            "source": "live",
            "api_key": None,
            "instrument": "nvda",
        }
    ]
    assert capsys.readouterr().out


def test_cli_out_writes_replayable_snapshot(
    sample_snapshot_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--out 落盘的快照必须能被 --source file 原样回放。"""
    target = tmp_path / "out.json"

    code = main(["--snapshot", str(sample_snapshot_path), "--out", str(target)])
    capsys.readouterr()
    replay = main(["--snapshot", str(target)])

    assert code == EXIT_OK
    assert target.is_file()
    assert replay == EXIT_OK


@pytest.mark.parametrize("raw", ["no-equals", "=1.0", "key="])
def test_cli_malformed_threshold_returns_two(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str], raw: str
) -> None:
    """阈值必须是 KEY=VALUE，格式不对要报错而不是忽略（整句逐字）。"""
    code = main(["--snapshot", str(sample_snapshot_path), "--threshold", raw])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == (
        f"快照校验失败：--threshold: 格式必须是 KEY=VALUE，收到：{raw}\n"
    )


def test_cli_threshold_splits_on_first_equals_only(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """KEY=VALUE 只按**第一个**等号切（partition，不是 rpartition）。"""
    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--threshold",
            "zone_window_pct=0.05=0.06",
        ]
    )

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == (
        "快照校验失败：--threshold.zone_window_pct: 值必须是数字，收到：0.05=0.06\n"
    )


def test_cli_instrument_btc_matches_default(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """显式 --instrument btc 与省略参数输出一致。"""
    default = main(["--snapshot", str(sample_snapshot_path), "--format", "json"])
    default_out = capsys.readouterr().out

    explicit = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--format",
            "json",
            "--instrument",
            "btc",
        ]
    )

    assert explicit == default
    assert capsys.readouterr().out == default_out


def test_cli_unknown_instrument_exits_two(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """品种不在注册表里时由 argparse 以退出码 2 拒绝，并指出参数名。"""
    with pytest.raises(SystemExit) as error:
        main(["--snapshot", str(sample_snapshot_path), "--instrument", "xau"])

    assert error.value.code == EXIT_INPUT_ERROR
    assert "instrument" in capsys.readouterr().err


def test_cli_us_instrument_is_accepted(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """美股标的在注册表里，--instrument nvda 必须被接受（file 模式不联网）。"""
    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--format",
            "json",
            "--instrument",
            "nvda",
        ]
    )

    assert code == EXIT_OK
    assert json.loads(capsys.readouterr().out)["price"] == pytest.approx(48_400.0)


def test_cli_non_numeric_threshold_returns_two(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """阈值取值必须是数字，并指出是哪个键（整句逐字）。"""
    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--threshold",
            "zone_window_pct=abc",
        ]
    )

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == (
        "快照校验失败：--threshold.zone_window_pct: 值必须是数字，收到：abc\n"
    )


def _view(
    gate_status: GateStatus = "APPROVE", reason: str = "APPROVED"
) -> DecisionView:
    """最小的决策视图：只用于验证 CLI 的渲染/退出码分支。"""
    return DecisionView(
        as_of=FIXED_AS_OF,
        symbol="BTCUSDT",
        decision="NO_TRADE",
        no_trade_reason="L5_ODDS_BELOW_THRESHOLD",
        entry_price=None,
        stop_loss=None,
        take_profit=None,
        position_size_pct=None,
        leverage=None,
        confidence=0.0,
        gate_status=gate_status,
        gate_reason=reason,
        data_gaps=(),
        notes=(),
    )


def _option_table(parser: argparse.ArgumentParser) -> list[dict[str, object]]:
    """把 argparse 的每个选项摊成一行（顺序 = 声明顺序）。"""
    rows: list[dict[str, object]] = []
    for action in parser._actions:  # argparse 的选项表就是契约本身（不含 -h 帮助项）
        if action.dest == "help":
            continue
        rows.append(
            {
                "flag": action.option_strings[0],
                "dest": action.dest,
                "kind": type(action).__name__,
                "default": action.default,
                "choices": None if action.choices is None else tuple(action.choices),
                "metavar": action.metavar,
                "help": action.help,
            }
        )
    return rows


def test_parser_contract_is_exact() -> None:
    """CLI 参数表逐项钉死：选项名 / 默认值 / 可选值 / metavar / 动作 / 帮助文本。"""
    parser = _build_parser()

    assert parser.prog == "ss-panel"
    assert parser.description == "Structure_Sentinel：事件窗口五步结构化面板"
    assert _option_table(parser) == [
        {
            "flag": "--snapshot",
            "dest": "snapshot",
            "kind": "_StoreAction",
            "default": str(DEFAULT_SNAPSHOT),
            "choices": None,
            "metavar": None,
            "help": f"快照 JSON 路径（默认 {DEFAULT_SNAPSHOT}）；file 回放与加密 live 使用",
        },
        {
            "flag": "--source",
            "dest": "source",
            "kind": "_StoreAction",
            "default": "file",
            "choices": ("file", "live"),
            "metavar": None,
            "help": (
                "数据来源：file 回放快照文件；live 用适配器实时数据"
                "（加密需 COINGLASS key，非加密不混基准快照）"
            ),
        },
        {
            "flag": "--out",
            "dest": "out",
            "kind": "_StoreAction",
            "default": None,
            "choices": None,
            "metavar": "PATH",
            "help": "把本次使用的快照落盘，便于事后回放与复盘",
        },
        {
            "flag": "--format",
            "dest": "format",
            "kind": "_StoreAction",
            "default": "text",
            "choices": ("text", "json"),
            "metavar": None,
            "help": "输出格式，默认 text",
        },
        {
            "flag": "--instrument",
            "dest": "instrument",
            "kind": "_StoreAction",
            "default": "btc",
            "choices": tuple(available_instruments()),
            "metavar": None,
            "help": "品种标识（对应 data/instruments/<instrument>.json）；当前已注册 18 个",
        },
        {
            "flag": "--threshold",
            "dest": "threshold",
            "kind": "_AppendAction",
            "default": [],
            "choices": None,
            "metavar": "KEY=VALUE",
            "help": "覆盖判定阈值，可重复，例如 --threshold zone_window_pct=0.5",
        },
        {
            "flag": "--plan",
            "dest": "plan",
            "kind": "_StoreTrueAction",
            "default": False,
            "choices": None,
            "metavar": None,
            "help": "决策模式：跑十层引擎 + 风控闸门，输出结论（默认只输出，不落盘）",
        },
        {
            "flag": "--record",
            "dest": "record",
            "kind": "_StoreTrueAction",
            "default": False,
            "choices": None,
            "metavar": None,
            "help": "与 --plan 同用：把成交写入交易日志并更新当日状态（需 --data-dir）",
        },
        {
            "flag": "--data-dir",
            "dest": "data_dir",
            "kind": "_StoreAction",
            "default": None,
            "choices": None,
            "metavar": "PATH",
            "help": "状态与交易日志目录（如 data/state）；给出时启用 L9 纪律层",
        },
        {
            "flag": "--live-trading",
            "dest": "live_trading",
            "kind": "_StoreTrueAction",
            "default": False,
            "choices": None,
            "metavar": None,
            "help": "显式请求实盘（本仓库未实现，传了直接退出码 2）",
        },
        {
            "flag": "--fail-on-reject",
            "dest": "fail_on_reject",
            "kind": "_StoreTrueAction",
            "default": False,
            "choices": None,
            "metavar": None,
            "help": "闸门非 APPROVE 时返回退出码 5（便于脚本/告警）",
        },
    ]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--live-trading"], cli.LIVE_REFUSED),
        (["--record"], "--record 只能与 --plan 一起使用"),
        (
            ["--plan", "--record"],
            "--record 需要 --data-dir（状态与交易日志的落地目录）",
        ),
        (
            ["--plan", "--out", "x.json"],
            "--out 仅面板模式支持；计划模式不落盘快照，请去掉 --out",
        ),
    ],
    ids=[
        "live-trading",
        "record-without-plan",
        "record-without-data-dir",
        "plan-with-out",
    ],
)
def test_preflight_refusals_are_exact(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    argv: list[str],
    expected: str,
) -> None:
    """预检拒绝必须逐字写上 stderr，同时留一条 ERROR 日志（两处内容都要对）。"""
    with caplog.at_level(logging.ERROR, logger="structure_sentinel.api.cli"):
        code = main([*argv, "--snapshot", str(tmp_path / "unused.json")])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err == f"{expected}\n"
    assert [record.getMessage() for record in caplog.records] == [expected]


def test_plan_forwards_every_request_field(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """--plan 把 CLI 参数逐字段翻译成 DecisionRequest（不许丢、不许写死 None）。"""
    captured: list[DecisionRequest] = []

    def _spy(request: DecisionRequest) -> DecisionView:
        captured.append(request)
        return _view()

    monkeypatch.setattr(cli, "run_decision", _spy)
    monkeypatch.setenv(cli.API_KEY_ENV, "KEY")

    code = main(
        [
            "--plan",
            "--snapshot",
            "snap.json",
            "--source",
            "live",
            "--instrument",
            "nvda",
            "--data-dir",
            "state",
            "--record",
        ]
    )

    assert code == EXIT_OK
    assert captured == [
        DecisionRequest(
            snapshot_path=Path("snap.json"),
            source="live",
            instrument="nvda",
            api_key="KEY",
            state_dir=Path("state"),
            record=True,
        )
    ]

    captured.clear()
    monkeypatch.delenv(cli.API_KEY_ENV)
    main(["--plan", "--snapshot", "snap.json"])

    assert captured == [
        DecisionRequest(snapshot_path=Path("snap.json"), state_dir=None)
    ]


def test_plan_output_is_exact(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """计划模式输出必须等于 renderer(view) + 单个换行（渲染器由 --format 决定）。"""
    view = _view()
    monkeypatch.setattr(cli, "run_decision", lambda request: view)

    code = main(["--plan", "--format", "json"])

    assert code == EXIT_OK
    assert capsys.readouterr().out == cli.render_decision_json(view) + "\n"

    code = main(["--plan"])

    assert code == EXIT_OK
    assert capsys.readouterr().out == cli.render_decision_text(view) + "\n"


@pytest.mark.parametrize(
    ("error", "expected_code", "prefix"),
    [
        (SnapshotValidationError("x", "y"), EXIT_INPUT_ERROR, "输入校验失败："),
        (DataSourceError("boom"), EXIT_DATA_SOURCE_ERROR, "数据源不可用："),
    ],
    ids=["validation", "data-source"],
)
def test_plan_error_paths_are_exact(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_code: int,
    prefix: str,
) -> None:
    """计划模式的两类异常：退出码与整句 stderr 都要对。"""

    def _boom(request: DecisionRequest) -> DecisionView:
        raise error

    monkeypatch.setattr(cli, "run_decision", _boom)

    code = main(["--plan"])

    assert code == expected_code
    assert capsys.readouterr().err == f"{prefix}{error}\n"


@pytest.mark.parametrize(
    "case",
    [
        ("APPROVE", "APPROVED", False, EXIT_OK),
        ("APPROVE", "APPROVED", True, EXIT_OK),
        ("REJECT", "BLACKOUT", False, EXIT_OK),
        ("REJECT", "BLACKOUT", True, EXIT_REJECTED),
        ("NEED_CONFIRM", "NEED_HUMAN", True, EXIT_REJECTED),
    ],
    ids=["approve", "approve-flag", "reject-no-flag", "reject-flag", "confirm-flag"],
)
def test_plan_fail_on_reject(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[GateStatus, str, bool, int],
) -> None:
    """`--fail-on-reject` 只对「非 APPROVE」返回 5；不带它时永远 0。"""
    status, reason, fail_on_reject, expected_code = case
    view = _view(status, reason)
    monkeypatch.setattr(cli, "run_decision", lambda request: view)
    argv = ["--plan", "--format", "json"]
    if fail_on_reject:
        argv.append("--fail-on-reject")

    code = main(argv)

    stderr = capsys.readouterr().err
    assert code == expected_code
    if expected_code == EXIT_REJECTED:
        assert stderr == f"闸门未放行（{status}）：{reason}\n"
    else:
        assert stderr == ""


def test_panel_forwards_snapshot_args(
    sample_snapshot_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """面板路径把 --snapshot/--source/--instrument/api_key 原样交给 collect_snapshot。"""
    calls: list[dict[str, object]] = []
    snapshot = load_snapshot(sample_snapshot_path)

    def _spy(**kwargs: object) -> object:
        calls.append(dict(kwargs))
        return snapshot

    monkeypatch.setattr(cli, "collect_snapshot", _spy)
    monkeypatch.setenv(cli.API_KEY_ENV, "KEY")

    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--source",
            "live",
            "--instrument",
            "nvda",
        ]
    )

    assert code == EXIT_OK
    assert calls == [
        {
            "snapshot_path": sample_snapshot_path,
            "source": "live",
            "api_key": "KEY",
            "instrument": "nvda",
        }
    ]


def test_panel_text_output_is_exact(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """默认 text 格式输出必须等于 render_text(panel) + 单个换行。"""
    code = main(["--snapshot", str(sample_snapshot_path)])

    panel = build_panel(load_snapshot(sample_snapshot_path))
    assert code == EXIT_OK
    assert capsys.readouterr().out == render_text(panel) + "\n"


def test_panel_json_output_is_exact(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--format json 输出必须等于 render_json(panel) + 单个换行。"""
    code = main(["--snapshot", str(sample_snapshot_path), "--format", "json"])

    panel = build_panel(load_snapshot(sample_snapshot_path))
    assert code == EXIT_OK
    assert capsys.readouterr().out == render_json(panel) + "\n"


def test_panel_logs_render_line_at_debug(
    sample_snapshot_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """渲染留痕：DEBUG 行必须整句等于「渲染面板：as_of=… price=…」。"""
    panel = build_panel(load_snapshot(sample_snapshot_path))

    with caplog.at_level(logging.DEBUG, logger="structure_sentinel.api.cli"):
        main(["--snapshot", str(sample_snapshot_path)])

    assert [record.getMessage() for record in caplog.records] == [
        f"渲染面板：as_of={panel.as_of} price={panel.price}"
    ]


def test_panel_data_source_error_returns_three(
    sample_snapshot_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """取数失败返回 3，并发出一整句 stderr（不许写成 None）。"""

    def _boom(**kwargs: object) -> object:
        raise DataSourceError("上游挂了")

    monkeypatch.setattr(cli, "collect_snapshot", _boom)

    code = main(["--snapshot", str(sample_snapshot_path)])

    assert code == EXIT_DATA_SOURCE_ERROR
    assert capsys.readouterr().err == "数据源不可用：上游挂了\n"
