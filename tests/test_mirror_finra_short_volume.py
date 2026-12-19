"""卡 8-16：FINRA 镜像脚本（instruments symbol 读取 / 回溯 / 周末跳过 / 退出码）。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from scripts import mirror_finra_short_volume as cli
from structure_sentinel.services.sources import DataSourceError

HEADER = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market"
OUT_NAME = "latest.json"


class _FinraFiles:
    """假文本传输：按 URL 里的 YYYYMMDD 命中文件，否则 404 式 DataSourceError。"""

    def __init__(self, files: Mapping[str, str]) -> None:
        self._files = files
        self.calls: list[str] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append(url)
        for day, text in sorted(self._files.items()):
            if day in url:
                return text
        raise DataSourceError(f"HTTP 404：{url}")


def _daily(*rows: str) -> str:
    return "\n".join([HEADER, *rows]) + "\n"


def _instruments(tmp_path: Path) -> Path:
    """写三份 instruments：NVDA / MSFT（US_STOCK）+ BTC（CRYPTO，应被排除）。"""
    directory = tmp_path / "instruments"
    directory.mkdir()
    for name, payload in {
        "nvda.json": {
            "instrument": "nvda",
            "asset_class": "US_STOCK",
            "symbol": "NVDA",
        },
        "msft.json": {
            "instrument": "msft",
            "asset_class": "US_STOCK",
            "symbol": "MSFT",
        },
        "btc.json": {"instrument": "btc", "asset_class": "CRYPTO", "symbol": "BTCUSDT"},
    }.items():
        (directory / name).write_text(json.dumps(payload), encoding="utf-8")
    return directory


def _run(
    monkeypatch: pytest.MonkeyPatch,
    files: Mapping[str, str],
    argv: list[str],
) -> _FinraFiles:
    transport = _FinraFiles(files)
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)
    cli.main(argv)
    return transport


def test_cli_builds_mirror_payload_from_instruments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """默认 symbol = instruments 的 US_STOCK；只镜像这些 symbol；摘要 + JSON 落盘。"""
    files = {
        "20261218": _daily(
            "20261218|NVDA|1200000|5000|3000000|CNMS",
            "20261218|MSFT|800000|0|1600000|CNMS",
            "20261218|OTHER|1|0|2|CNMS",
        )
    }
    out = tmp_path / OUT_NAME

    transport = _FinraFiles(files)
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)
    code = cli.main(
        [
            "--instruments-dir",
            str(_instruments(tmp_path)),
            "--today",
            "2026-12-18",
            "--days-back",
            "1",
            "--out",
            str(out),
        ]
    )

    assert code == cli.EXIT_OK
    body = out.read_text(encoding="utf-8")
    payload: dict[str, Any] = json.loads(body)
    assert payload["date"] == "2026-12-18"
    assert sorted(payload["symbols"]) == ["MSFT", "NVDA"]
    assert payload["symbols"]["NVDA"]["short_ratio"] == pytest.approx(0.4)
    assert payload["symbols"]["NVDA"]["short_volume"] == pytest.approx(1_200_000.0)
    assert payload["symbols"]["MSFT"]["short_ratio"] == pytest.approx(0.5)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    assert capsys.readouterr().out == f"date=2026-12-18 symbols=2 sha256={digest}\n"
    assert len(transport.calls) == 1


def test_cli_symbols_override_instruments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--symbols 覆盖目录（小写会转大写；单个 symbol）。"""
    files = {"20261218": _daily("20261218|NVDA|1|0|2|CNMS", "20261218|MSFT|1|0|2|CNMS")}
    out = tmp_path / OUT_NAME

    _run(
        monkeypatch,
        files,
        [
            "--symbols",
            "nvda",
            "--today",
            "2026-12-18",
            "--days-back",
            "1",
            "--out",
            str(out),
        ],
    )

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert sorted(payload["symbols"]) == ["NVDA"]
    assert "symbols=1" in capsys.readouterr().out


def test_cli_falls_back_to_previous_day(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """当天文件不在（404）→ 回溯到前一交易日。"""
    files = {"20261217": _daily("20261217|NVDA|1|0|2|CNMS")}
    out = tmp_path / OUT_NAME

    transport = _run(
        monkeypatch,
        files,
        [
            "--symbols",
            "NVDA",
            "--today",
            "2026-12-18",
            "--days-back",
            "2",
            "--out",
            str(out),
        ],
    )

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["date"] == "2026-12-17"
    assert [url[-21:] for url in transport.calls] == [
        "CNMSshvol20261218.txt",
        "CNMSshvol20261217.txt",
    ]


def test_cli_skips_weekends(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """周末不发请求（2026-12-20 周日往前 3 天 → 只试 18 号）。"""
    files = {"20261218": _daily("20261218|NVDA|1|0|2|CNMS")}

    transport = _run(
        monkeypatch,
        files,
        [
            "--symbols",
            "NVDA",
            "--today",
            "2026-12-20",
            "--days-back",
            "3",
            "--out",
            str(tmp_path / OUT_NAME),
        ],
    )

    assert len(transport.calls) == 1
    assert "20261218" in transport.calls[0]


def test_cli_missing_everywhere_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """窗口内没有可用文件 → exit 2 + stderr，且不写输出。"""
    out = tmp_path / OUT_NAME
    transport = _FinraFiles({})
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)

    code = cli.main(
        [
            "--symbols",
            "NVDA",
            "--today",
            "2026-12-18",
            "--days-back",
            "1",
            "--out",
            str(out),
        ]
    )

    assert code == cli.EXIT_INPUT_ERROR
    assert "没有可用 FINRA 日文件" in capsys.readouterr().err
    assert not out.exists()


def test_cli_no_us_stock_symbols_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruments 目录里没有 US_STOCK → exit 2。"""
    directory = tmp_path / "instruments"
    directory.mkdir()
    (directory / "btc.json").write_text(
        json.dumps({"asset_class": "CRYPTO", "symbol": "BTCUSDT"}), encoding="utf-8"
    )
    monkeypatch.setattr(cli, "_text_transport", _FinraFiles)

    code = cli.main(
        [
            "--instruments-dir",
            str(directory),
            "--today",
            "2026-12-18",
            "--out",
            str(tmp_path / OUT_NAME),
        ]
    )

    assert code == cli.EXIT_INPUT_ERROR
    assert "没有可镜像的 symbol" in capsys.readouterr().err


def test_cli_bad_instruments_json_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """instruments 里有坏 JSON → exit 2（不抛栈）。"""
    directory = tmp_path / "instruments"
    directory.mkdir()
    (directory / "bad.json").write_text("not json", encoding="utf-8")
    monkeypatch.setattr(cli, "_text_transport", _FinraFiles)

    code = cli.main(
        [
            "--instruments-dir",
            str(directory),
            "--today",
            "2026-12-18",
            "--out",
            str(tmp_path / OUT_NAME),
        ]
    )

    assert code == cli.EXIT_INPUT_ERROR
    assert capsys.readouterr().err


def test_cli_base_url_override_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """--base-url 覆盖 FINRA URL 模板。"""
    files = {"20261218": _daily("20261218|NVDA|1|0|2|CNMS")}

    transport = _run(
        monkeypatch,
        files,
        [
            "--symbols",
            "NVDA",
            "--today",
            "2026-12-18",
            "--days-back",
            "1",
            "--base-url",
            "https://finra.local/{day}.txt",
            "--out",
            str(tmp_path / OUT_NAME),
        ],
    )

    assert transport.calls == ["https://finra.local/20261218.txt"]


def test_cli_rows_without_wanted_symbols_yield_empty_map(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """日文件存在但不含任何入选 symbol → 仍记录交易日（symbols 为空对象）。"""
    files = {"20261218": _daily("20261218|NVDA|1|0|2|CNMS")}
    out = tmp_path / OUT_NAME
    transport = _FinraFiles(files)
    monkeypatch.setattr(cli, "_text_transport", lambda: transport)

    code = cli.main(
        [
            "--symbols",
            "TSLA",
            "--today",
            "2026-12-18",
            "--days-back",
            "1",
            "--out",
            str(out),
        ]
    )

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert code == cli.EXIT_OK
    assert payload == {"date": "2026-12-18", "symbols": {}}
    assert "symbols=0" in capsys.readouterr().out
