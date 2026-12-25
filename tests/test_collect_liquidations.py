"""卡 9-54：`scripts/collect_liquidations.py` —— 采集循环 / 按天落盘 / 退出码（假流注入）。"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import collect_liquidations as c
from structure_sentinel.services.sources.binance_forceorder import LiquidationEvent

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
DAY_MS = 1_798_070_400_000  # 2026-12-24T00:00:00Z
NEXT_DAY_MS = DAY_MS + 86_400_000


def _event(
    symbol: str = "BTCUSDT", price: float = 100.0, qty: float = 2.0, ms: int = DAY_MS
) -> LiquidationEvent:
    return LiquidationEvent(
        symbol=symbol, side="SELL", price=price, quantity=qty, event_ms=ms
    )


class _Stream:
    """假流：按预设批吐出事件（不连网）。"""

    def __init__(self, batches: Sequence[tuple[LiquidationEvent, ...]]) -> None:
        self._batches = batches
        self.calls: list[float] = []

    def events(self, *, max_seconds: float) -> Iterable[tuple[LiquidationEvent, ...]]:
        self.calls.append(max_seconds)
        yield from self._batches


def test_append_events_writes_daily_jsonl_and_appends(tmp_path: Path) -> None:
    """按 UTC 日期分文件；第二次写是**追加**（不是覆盖）；返回写入字节数。"""
    written = c.append_events([_event(), _event(ms=NEXT_DAY_MS)], tmp_path)
    day_one = tmp_path / "2026-12-24.jsonl"
    day_two = tmp_path / "2026-12-25.jsonl"
    first_day_bytes = len(day_one.read_bytes())

    again = c.append_events([_event(symbol="ETHUSDT")], tmp_path)

    assert written == first_day_bytes + len(day_two.read_bytes())
    assert len(day_one.read_bytes()) == first_day_bytes + again
    lines = [
        json.loads(line) for line in day_one.read_text(encoding="utf-8").splitlines()
    ]
    assert [row["symbol"] for row in lines] == ["BTCUSDT", "ETHUSDT"]
    assert lines[0] == {
        "ts": DAY_MS,
        "symbol": "BTCUSDT",
        "side": "SELL",
        "price": 100.0,
        "qty": 2.0,
    }


def test_collect_totals_and_top_symbols(tmp_path: Path) -> None:
    """统计口径：批数 / 事件数 / 名义额 / 头部品种；空批不计数。"""
    stream = _Stream(
        (
            (_event(), _event(symbol="ETHUSDT", qty=1.0)),
            (),
            (_event(symbol="ETHUSDT", qty=3.0),),
        )
    )

    summary = c.collect(stream, max_seconds=1.0, out_dir=tmp_path, max_events=0)

    assert (summary["batches"], summary["events"]) == (2, 3)
    assert summary["notional_usd"] == pytest.approx(200.0 + 100.0 + 300.0)
    assert summary["top_symbols"] == [("ETHUSDT", 2), ("BTCUSDT", 1)]
    assert summary["bytes"] > 0


def test_collect_stops_at_max_events(tmp_path: Path) -> None:
    """``--max-events`` 到量即停（拿到第 1 批就够 1 条时不再消费后面的批）。"""
    stream = _Stream(((_event(),), (_event(),), (_event(),)))

    summary = c.collect(stream, max_seconds=1.0, out_dir=tmp_path, max_events=1)

    assert (summary["batches"], summary["events"]) == (1, 1)


def test_main_renders_text_and_writes_file(tmp_path: Path) -> None:
    """入口：跑完写文件 + 打印摘要；退出码 0。"""
    stream = _Stream(((_event(),),))

    code = c.main(
        ["--minutes", "0.5", "--out-dir", str(tmp_path)], stream=stream, clock=NOW
    )

    assert code == c.EXIT_OK
    assert stream.calls == [30.0]
    assert (tmp_path / "2026-12-24.jsonl").is_file()


def test_main_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``--json`` 打印机读摘要（字段固定）。"""
    code = c.main(
        ["--minutes", "1", "--out-dir", str(tmp_path), "--json"],
        stream=_Stream(((_event(),),)),
        clock=NOW,
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == c.EXIT_OK
    assert set(payload) == {"batches", "events", "bytes", "notional_usd", "top_symbols"}


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--minutes", "0"], "--minutes 必须 > 0"),
        (["--max-events", "-1"], "--max-events 不能为负"),
    ],
    ids=["minutes", "max-events"],
)
def test_main_rejects_bad_arguments(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """参数非法 → 退出码 2 + stderr 明确说哪条。"""
    code = c.main(argv, stream=_Stream(()))

    assert code == c.EXIT_INPUT_ERROR
    assert message in capsys.readouterr().err


def test_render_text_lists_summary_lines(tmp_path: Path) -> None:
    """摘要文本必须带落盘目录 / 批与事件数 / 名义额（人读时第一眼就能判断有没有收到）。"""
    text = c.render_text(
        {
            "batches": 2,
            "events": 3,
            "bytes": 120,
            "notional_usd": 1234.0,
            "top_symbols": [("BTCUSDT", 3)],
        },
        out_dir=tmp_path,
        stamp="2026-12-25T10:00:00Z",
    )

    assert "清算流采集完成  2026-12-25T10:00:00Z" in text
    assert "2 / 3" in text
    assert "BTCUSDT×3" in text
    assert "$1,234" in text
