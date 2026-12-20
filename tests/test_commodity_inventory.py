"""卡 9-25：`scripts/commodity_inventory.py` —— 库存读数编排（注入 fetch / clock）。"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import commodity_inventory as script
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.sources.eastmoney_inventory import InventoryPoint

NOW = datetime(2026, 12, 20, 5, 0, 0, tzinfo=timezone.utc)
STAMP = "2026-12-20T05:00:00Z"
SINCE_DEFAULT = "2026-11-30"
RB_ROWS: tuple[InventoryPoint, ...] = (
    InventoryPoint("2026-12-17", 125156.0, None),
    InventoryPoint("2026-12-18", 123456.0, -1700.0),
)
M_ROWS: tuple[InventoryPoint, ...] = (InventoryPoint("2026-12-18", 5000.0, 10.0),)


class _Fetcher:
    """离线替身：按品种返回预置行；``fail`` 里的品种抛 ``DataSourceError``。"""

    def __init__(
        self,
        rows: dict[str, tuple[InventoryPoint, ...]] | None = None,
        *,
        fail: tuple[str, ...] = (),
    ) -> None:
        self._rows = rows if rows is not None else {"RB": RB_ROWS, "M": M_ROWS}
        self._fail = fail
        self.calls: list[tuple[str, str]] = []

    def __call__(self, product: str, since: str) -> tuple[InventoryPoint, ...]:
        self.calls.append((product, since))
        if product in self._fail:
            raise DataSourceError(f"网络挂了（{product}）")
        return self._rows.get(product, ())


def test_main_markdown_prints_tables_and_notes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    fetcher = _Fetcher()

    code = script.main([], fetch=fetcher, clock=lambda: NOW)

    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert fetcher.calls == [("RB", SINCE_DEFAULT), ("M", SINCE_DEFAULT)]
    assert out.startswith("# 商品库存（仓单） · 2026-12-20\n")
    assert f"- 生成时间（UTC）：{STAMP}" in out
    assert f"- 窗口起点：{SINCE_DEFAULT}" in out
    assert "## RB（2 条）" in out
    assert "| 2026-12-17 | 125156 | - |" in out
    assert "| 2026-12-18 | 123456 | -1700 |" in out
    assert "## M（1 条）" in out
    assert f"- {script.INVENTORY_NOTES[0]}" in out


def test_main_days_shift_since(capsys: pytest.CaptureFixture[str]) -> None:
    fetcher = _Fetcher()

    script.main(["--products", "RB", "--days", "5"], fetch=fetcher, clock=lambda: NOW)

    assert fetcher.calls == [("RB", "2026-12-15")]
    assert capsys.readouterr().out


def test_main_out_writes_json_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "nested" / "inventory.json"

    code = script.main(["--out", str(target)], fetch=_Fetcher(), clock=lambda: NOW)

    assert code == script.EXIT_OK
    assert capsys.readouterr().out == ""
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["generated_at"] == STAMP
    assert payload["since"] == SINCE_DEFAULT
    assert payload["products"][0]["product"] == "RB"
    assert payload["products"][0]["error"] is None
    assert payload["products"][0]["rows"][1] == {
        "date": "2026-12-18",
        "warrant": 123456.0,
        "change": -1700.0,
    }


def test_main_json_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    code = script.main(
        ["--json", "--products", "RB"], fetch=_Fetcher(), clock=lambda: NOW
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == script.EXIT_OK
    assert payload["products"][0]["rows"][0]["date"] == "2026-12-17"


def test_main_single_failure_does_not_block(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = script.main([], fetch=_Fetcher(fail=("M",)), clock=lambda: NOW)

    out = capsys.readouterr().out
    assert code == script.EXIT_OK
    assert "## RB（2 条）" in out
    assert "## M（取数失败）" in out
    assert "- 错误：DataSourceError: 网络挂了（M）" in out


def test_main_all_failed_returns_exit_1() -> None:
    code = script.main([], fetch=_Fetcher(fail=("RB", "M")), clock=lambda: NOW)

    assert code == script.EXIT_ALL_FAILED


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--days", "0"], "--days 必须 ≥ 1"),
        (["--products", " , "], "--products 不能为空"),
    ],
)
def test_main_rejects_bad_args(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = script.main(argv, fetch=_Fetcher(), clock=lambda: NOW)

    captured = capsys.readouterr()
    assert code == script.EXIT_INPUT_ERROR
    assert captured.out == ""
    assert captured.err.strip() == message


def test_render_markdown_empty_rows_uses_placeholder() -> None:
    report = script.InventoryReport(
        generated_at=STAMP,
        since=SINCE_DEFAULT,
        products=(script.ProductInventory(product="RB", rows=()),),
    )

    text = script.render_markdown(report)

    assert "## RB（0 条）" in text
    assert script.EMPTY in text


def test_render_json_is_sorted_and_round_trips() -> None:
    report = script.InventoryReport(
        generated_at=STAMP,
        since=SINCE_DEFAULT,
        products=(script.ProductInventory(product="RB", rows=RB_ROWS),),
    )

    text = script.render_json(report)

    payload = json.loads(text)
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    assert payload["products"][0]["rows"][0] == {
        "date": "2026-12-17",
        "warrant": 125156.0,
        "change": None,
    }


def test_main_uses_sys_argv_when_argv_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["commodity_inventory.py", "--products", "M"])

    code = script.main(None, fetch=_Fetcher(), clock=lambda: NOW)

    assert code == script.EXIT_OK
    assert "## M（1 条）" in capsys.readouterr().out
