"""卡 8-1：`scripts/run_pipeline_from_bars.py` —— 零 API key 的「看当前一根」。"""

from __future__ import annotations

import json
from typing import Any

import pytest

from scripts import run_pipeline_from_bars as cli

HOUR_MS = 3_600_000
BASE_MS = 1_700_000_000_000
BARS = 60
SHORT_BARS = 10
EXIT_INPUT_ERROR = 2


def _klines(count: int) -> list[list[Any]]:
    """构造 ``count`` 根递增 klines（价格缓慢上行，保证 volume_profile 有价格桶）。"""
    rows: list[list[Any]] = []
    for index in range(count):
        price = 100.0 + 0.05 * index
        rows.append(
            [
                BASE_MS + index * HOUR_MS,
                f"{price}",
                f"{price + 0.4}",
                f"{price - 0.4}",
                f"{price + 0.1}",
                "10.0",
            ]
        )
    return rows


class _FakeKlines:
    """离线替身：返回固定 klines 数组并记录请求参数（不发真实请求）。"""

    def __init__(self, rows: list[list[Any]]) -> None:
        self._rows = rows
        self.calls: list[dict[str, str]] = []

    def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
        self.calls.append({"url": url, **dict(params)})
        return self._rows


def test_text_output_contains_decision(capsys: pytest.CaptureFixture[str]) -> None:
    """正常路径：打印 TradePlan 摘要（含 symbol 与 decision）。"""
    transport = _FakeKlines(_klines(BARS))

    code = cli.main(["--instrument", "paxg", "--bars", str(BARS)], transport=transport)

    out = capsys.readouterr().out
    assert code == 0
    assert "symbol=PAXGUSDT" in out
    assert "decision=" in out
    assert transport.calls[0]["symbol"] == "PAXGUSDT"


def test_json_output_is_a_trade_plan(capsys: pytest.CaptureFixture[str]) -> None:
    """`--json` 输出可解析，且带决策字段（人工下单直接看这个）。"""
    transport = _FakeKlines(_klines(BARS))

    code = cli.main(
        ["--instrument", "nvda_b", "--bars", str(BARS), "--json"], transport=transport
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["symbol"] == "NVDABUSDT"
    assert payload["decision"] in {"TRADE", "NO_TRADE", "WAIT_CONFIRMATION"}


def test_too_few_requested_bars_is_rejected(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """少于 28 根（2×ADX）直接报错，不静默降级。"""
    code = cli.main(
        ["--instrument", "paxg", "--bars", "10"], transport=_FakeKlines(_klines(BARS))
    )

    assert code == EXIT_INPUT_ERROR
    assert "至少需要" in capsys.readouterr().err


def test_short_history_from_exchange_is_rejected(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """交易所只给回 10 根（新上市标的常见）→ exit 2，而不是拿不够的样本硬跑。"""
    code = cli.main(
        ["--instrument", "coin_b", "--bars", str(BARS)],
        transport=_FakeKlines(_klines(SHORT_BARS)),
    )

    captured = capsys.readouterr()
    assert code == EXIT_INPUT_ERROR
    assert "K 线不足" in captured.err


def test_unknown_interval_is_rejected_by_argparse() -> None:
    """`--interval` 只接受已知周期（否则时间跨度算错）。"""
    with pytest.raises(SystemExit):
        cli.main(["--instrument", "paxg", "--interval", "3m"])
