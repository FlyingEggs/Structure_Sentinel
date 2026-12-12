"""接口层：CLI 参数、输出格式与错误返回码。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structure_sentinel.api.cli import EXIT_INPUT_ERROR, EXIT_OK, main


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
    """没有 API key 时 live 模式必须直接拒绝，不能悄悄退回离线数据。"""
    monkeypatch.delenv("COINGLASS_API_KEY", raising=False)

    code = main(["--snapshot", str(sample_snapshot_path), "--source", "live"])

    assert code == EXIT_INPUT_ERROR
    assert "COINGLASS_API_KEY" in capsys.readouterr().err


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
    """阈值必须是 KEY=VALUE，格式不对要报错而不是忽略。"""
    code = main(["--snapshot", str(sample_snapshot_path), "--threshold", raw])

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err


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
    """阈值取值必须是数字，并指出是哪个键。"""
    code = main(
        [
            "--snapshot",
            str(sample_snapshot_path),
            "--threshold",
            "zone_window_pct=abc",
        ]
    )

    assert code == EXIT_INPUT_ERROR
    assert "zone_window_pct" in capsys.readouterr().err
