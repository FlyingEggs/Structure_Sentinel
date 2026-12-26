"""卡 9-61：`services/liquidation_stats.py` —— 本地清算流聚合（采样；无数据 → ``None``）。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest

from structure_sentinel.models.analysis import liquidation_evidence
from structure_sentinel.services import liquidation_stats as ls

NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
NOW_MS = int(NOW.timestamp() * 1000)
HOUR_MS = 3_600_000
BTC = "BTCUSDT"
ETH = "ETHUSDT"
TWO = 2
LONG_USD = 100.0
SHORT_USD = 300.0
NOTIONAL_200 = 200.0
SHORT_SHARE = 0.75


def _line(**overrides: object) -> str:
    payload: dict[str, object] = {
        "ts": NOW_MS - HOUR_MS,
        "symbol": BTC,
        "side": "SELL",
        "price": 100.0,
        "qty": 2.0,
    }
    payload.update(overrides)
    return json.dumps(payload)


def test_parse_line_accepts_minimal_row() -> None:
    row = ls.parse_line(_line())

    assert row == ls.LiquidationRow(
        ts=NOW_MS - HOUR_MS, symbol=BTC, side="SELL", price=100.0, qty=2.0
    )
    assert row is not None
    assert row.notional_usd == NOTIONAL_200


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[]",
        json.dumps({"symbol": BTC, "side": "SELL", "price": 1.0, "qty": 1.0}),
        _line(ts=True),
        _line(ts="000"),
        _line(symbol=123),
        _line(symbol="  "),
        _line(side="HOLD"),
        _line(price=0),
        _line(qty=-1),
        _line(price="100"),
        _line(qty=None),
    ],
)
def test_parse_line_rejects_bad_shapes(line: str) -> None:
    assert ls.parse_line(line) is None


def test_parse_jsonl_skips_bad_lines_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger=ls.__name__)

    rows = ls.parse_jsonl("\n".join([_line(), "bad", "", _line(side="BUY")]))

    assert len(rows) == TWO
    assert "坏行 1 条" in caplog.text


def test_aggregate_splits_long_short_by_side() -> None:
    rows = (
        ls.LiquidationRow(
            ts=NOW_MS - HOUR_MS, symbol=BTC, side="SELL", price=100.0, qty=1.0
        ),
        ls.LiquidationRow(
            ts=NOW_MS - HOUR_MS, symbol=BTC, side="BUY", price=100.0, qty=3.0
        ),
    )

    evidence = ls.aggregate(rows, symbol=BTC, now_ms=NOW_MS)

    assert evidence is not None
    assert evidence.events == TWO
    assert evidence.long_usd == LONG_USD
    assert evidence.short_usd == SHORT_USD
    assert evidence.short_share == pytest.approx(SHORT_SHARE)
    assert evidence.sampled is True


def test_aggregate_ignores_other_symbols_and_outside_window() -> None:
    rows = (
        ls.LiquidationRow(
            ts=NOW_MS - 2 * 24 * HOUR_MS, symbol=BTC, side="SELL", price=1.0, qty=1.0
        ),
        ls.LiquidationRow(
            ts=NOW_MS + HOUR_MS, symbol=BTC, side="SELL", price=1.0, qty=1.0
        ),
        ls.LiquidationRow(
            ts=NOW_MS - HOUR_MS, symbol=ETH, side="SELL", price=1.0, qty=1.0
        ),
    )

    assert ls.aggregate(rows, symbol=BTC, now_ms=NOW_MS) is None


def test_aggregate_long_only_share_is_zero() -> None:
    rows = (
        ls.LiquidationRow(
            ts=NOW_MS - HOUR_MS, symbol=BTC, side="SELL", price=10.0, qty=1.0
        ),
    )

    evidence = ls.aggregate(rows, symbol=BTC, now_ms=NOW_MS)

    assert evidence is not None
    assert evidence.short_share == 0.0


@pytest.mark.parametrize(
    ("events", "long_usd", "short_usd"),
    [(0, 0.0, 0.0), (1, -1.0, 5.0), (1, 5.0, -1.0)],
)
def test_liquidation_evidence_rejects_empty_or_negative(
    events: int, long_usd: float, short_usd: float
) -> None:
    assert (
        liquidation_evidence(events=events, long_usd=long_usd, short_usd=short_usd)
        is None
    )


def test_load_window_missing_directory_returns_none(tmp_path: Path) -> None:
    missing = tmp_path / "absent"

    assert ls.load_window(missing, symbol=BTC, now=NOW) is None


def test_load_window_reads_all_files_and_filters_window(tmp_path: Path) -> None:
    old = json.dumps(
        {
            "ts": NOW_MS - 48 * HOUR_MS,
            "symbol": BTC,
            "side": "BUY",
            "price": 10.0,
            "qty": 1.0,
        }
    )
    (tmp_path / "2026-12-24.jsonl").write_text(old + "\n", encoding="utf-8")
    (tmp_path / "2026-12-26.jsonl").write_text(_line() + "\n", encoding="utf-8")

    evidence = ls.load_window(tmp_path, symbol=BTC, now=NOW)

    assert evidence is not None
    assert evidence.events == 1
    assert evidence.long_usd == NOTIONAL_200
    assert evidence.short_usd == 0.0


def test_load_window_treats_naive_now_as_utc(tmp_path: Path) -> None:
    (tmp_path / "2026-12-26.jsonl").write_text(_line() + "\n", encoding="utf-8")
    naive = NOW.replace(tzinfo=None)

    evidence = ls.load_window(tmp_path, symbol=BTC, now=naive)

    assert evidence is not None
    assert evidence.events == 1


def test_load_window_skips_unreadable_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger=ls.__name__)
    (tmp_path / "2026-12-26.jsonl").mkdir()  # 同名目录 → 读成 OSError

    assert ls.load_window(tmp_path, symbol=BTC, now=NOW) is None
    assert "清算流读取失败" in caplog.text
