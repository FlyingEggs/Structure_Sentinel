"""回测入口 CLI（卡 7-5 改造）：定长窗口 + ``--zones-from-bars`` 与静态区互斥。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import run_backtest as cli

SAMPLE_BARS = 34
TRADES_WITH_STATIC_ZONES = 1
SPREAD_BPS = "2"
COMMISSION_BPS = "4"


@pytest.fixture
def zones_file(project_root: Path) -> Path:
    """静态清算区夹具（与 ``--zones`` 的 JSON 格式一致）。"""
    return project_root / "tests" / "fixtures" / "history" / "btc_zones_sample.json"


def test_cli_text_report_without_zones(
    sample_bars_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """不给清算区 → 引擎在 L3 判无方向偏好 → 0 笔（正确行为，不是 bug）。"""
    code = cli.main(["--data", str(sample_bars_path)])

    out = capsys.readouterr().out
    assert code == 0
    assert "trades      : 0" in out
    assert "(no trades)" in out


def test_cli_json_with_static_zones(
    sample_bars_path: Path, zones_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """静态 ``--zones`` 仍可用：夹具口径下必须出 1 笔成交。"""
    code = cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--zones",
            str(zones_file),
            "--spread-bps",
            SPREAD_BPS,
            "--commission-bps",
            COMMISSION_BPS,
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["bars"] == SAMPLE_BARS
    assert payload["metrics"]["trades"] == TRADES_WITH_STATIC_ZONES
    assert payload["manifest"]["data_hash"]


def test_cli_zones_from_bars_runs(
    sample_bars_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--zones-from-bars``：逐 bar 尾随窗口现算清算区，不再依赖静态文件。"""
    code = cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--zones-from-bars",
            "--spread-bps",
            SPREAD_BPS,
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["bars"] == SAMPLE_BARS
    assert isinstance(payload["metrics"]["trades"], int)


def test_cli_rejects_both_zone_sources(
    sample_bars_path: Path, zones_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """静态清算区与逐 bar 现算必须二选一（同时给 → 退出码 2）。"""
    code = cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--zones",
            str(zones_file),
            "--zones-from-bars",
        ]
    )

    assert code == cli.EXIT_INPUT_ERROR
    assert "互斥" in capsys.readouterr().err


def test_cli_missing_data_file_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """数据文件不存在 → 退出码 2 + 说明（不能当成 0 笔成功）。"""
    code = cli.main(["--data", str(tmp_path / "missing.csv")])

    assert code == cli.EXIT_INPUT_ERROR
    assert "文件不存在" in capsys.readouterr().err


def test_cli_audit_flag_appends_audit_report(
    sample_bars_path: Path, zones_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--audit`` 追加诚实性审计结论（缺对照项就如实 NOT VERIFIED）。"""
    code = cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--zones",
            str(zones_file),
            "--spread-bps",
            SPREAD_BPS,
            "--audit",
        ]
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "=== BACKTEST AUDIT ===" in out
    assert "verdict     :" in out
