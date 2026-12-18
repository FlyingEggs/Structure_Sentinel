"""卡 8-4：`scripts/scan_us_market.py` —— 美股市值 Top-N 扫描 / 轮询（离线替身）。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts import scan_us_market as scan
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.eastmoney_us import (
    DEFAULT_ATTEMPTS,
    DEFAULT_KLINE_URL,
    DEFAULT_RANK_URL,
)
from structure_sentinel.services.sources.tencent_us import (
    DEFAULT_BASE_URL as TENCENT_URL,
)

TOP = 3
BARS = 250
EXIT_INPUT_ERROR = 2
SECOND_ROUND = 2
RANK_ROWS: tuple[dict[str, Any], ...] = (
    {"f12": "AAPL", "f13": 105, "f14": "苹果", "f20": 3000.0},
    {"f12": "MSFT", "f13": 105, "f14": "微软", "f20": 2000.0},
    {"f12": "JPM", "f13": 106, "f14": "摩根大通", "f20": 1000.0},
)


def _daily_rows(count: int) -> list[str]:
    start = date(2025, 1, 1)
    rows: list[str] = []
    for index in range(count):
        day = (start + timedelta(days=index)).isoformat()
        price = 100.0 + 0.05 * index
        rows.append(
            f"{day},{price:.3f},{price + 0.1:.3f},{price + 0.4:.3f},"
            f"{price - 0.4:.3f},1000000.0,0.0"
        )
    return rows


class _FakeTransport:
    """按 URL 分发：东财排名分页 / 东财 kline / 腾讯 kline；可注入失败。"""

    def __init__(
        self,
        *,
        fail_symbols: tuple[str, ...] = (),
        em_fail_symbols: tuple[str, ...] = (),
        fail_rank_calls: int = 0,
    ) -> None:
        self._klines = _daily_rows(BARS)
        self._tencent_rows: dict[str, list[list[str]]] = {
            "AAPL": [row.split(",")[:6] for row in self._klines]
        }
        self._fail = set(fail_symbols)
        self._em_fail = set(em_fail_symbols)
        self._fail_rank_calls = fail_rank_calls
        self.rank_calls = 0
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        self.calls.append((url, dict(params)))
        if url == DEFAULT_RANK_URL:
            self.rank_calls += 1
            if self.rank_calls <= self._fail_rank_calls:
                raise DataSourceError("fake: 排名挂")
            rows = list(RANK_ROWS) if int(params["pn"]) == 1 else []
            return {"data": {"total": len(rows), "diff": rows}}
        if url == DEFAULT_KLINE_URL:
            symbol = params["secid"].split(".", 1)[1]
            if symbol in self._fail or symbol in self._em_fail:
                raise DataSourceError(f"fake: kline 挂掉 {symbol}")
            return {"data": {"klines": self._klines}}
        if url == TENCENT_URL:
            code = params["param"].split(",", 1)[0]
            symbol = code[2:].rsplit(".", 1)[0]
            if symbol in self._fail:
                raise DataSourceError(f"fake: 腾讯挂掉 {symbol}")
            return {"data": {code: {"day": self._tencent_rows.get(symbol, [])}}}
        raise DataSourceError(f"unexpected url: {url}")


def test_scan_prints_decision_and_mcap(capsys: pytest.CaptureFixture[str]) -> None:
    """正常路径：每行带 `decision=` / `mcap=` / 缺失数据标注 / `change=NEW`。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_FakeTransport(),
        sleep=lambda _: None,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert out.count("decision=") == TOP
    assert out.count("mcap=") >= TOP
    assert out.count("change=NEW") == TOP
    assert "待观察池" in out
    for marker in ("gex=n/a", "etf=n/a", "macro=n/a", "funding=n/a"):
        assert marker in out
    assert "fuel=volume_profile(proxy)" in out
    assert out.count("bars_src=eastmoney") == TOP


def test_error_symbol_does_not_abort_scan(capsys: pytest.CaptureFixture[str]) -> None:
    """单 symbol kline 挂掉：该行 `decision=ERROR`，其余照常、exit 0。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_FakeTransport(fail_symbols=("MSFT",)),
        sleep=lambda _: None,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "decision=ERROR" in out
    assert "error=1" in out
    assert out.count("decision=") == TOP


def test_json_output_rows_have_fields(capsys: pytest.CaptureFixture[str]) -> None:
    """`--json` 输出行数组，按市值降序，字段齐全。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--json"],
        transport=_FakeTransport(),
        sleep=lambda _: None,
    )

    rows = json.loads(capsys.readouterr().out)
    assert code == 0
    assert [row["symbol"] for row in rows] == ["AAPL", "MSFT", "JPM"]
    for key in (
        "rank",
        "symbol",
        "market",
        "name",
        "market_cap_usd",
        "decision",
        "direction",
        "no_trade_reason",
        "odds",
        "reward_risk",
        "fuel",
        "gex",
        "etf",
        "macro",
        "funding",
        "bars_src",
        "change",
    ):
        assert key in rows[0]


def test_bars_below_min_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    """`--bars` 低于 MIN_BARS（200）直接报错（exit 2）。"""
    code = scan.main(
        ["--top", str(TOP), "--bars", "10"],
        transport=_FakeTransport(),
        sleep=lambda _: None,
    )

    assert code == EXIT_INPUT_ERROR
    assert "bars 必须" in capsys.readouterr().err


def test_sleep_between_symbols_only(capsys: pytest.CaptureFixture[str]) -> None:
    """限流友好：第 1 个 symbol 不等，之后每个之间等一次（3 个 symbol → 2 次）。"""
    calls: list[float] = []

    code = scan.main(
        ["--top", str(TOP), "--sleep", "1.5"],
        transport=_FakeTransport(),
        sleep=calls.append,
    )

    capsys.readouterr()
    assert code == 0
    assert calls == [1.5, 1.5]


# —— 轮询（同 8-3）：循环 / 状态落盘 / 告警 ————————————————————————————————


def test_loop_hours_repeats_rounds_and_sleeps(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`--loop-hours` 循环 + `--max-rounds` 收敛；轮间 sleep 由替身记录。"""
    calls: list[float] = []

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--loop-hours", "0.5", "--max-rounds", "2"],
        transport=_FakeTransport(),
        sleep=calls.append,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert calls == [1800.0]
    assert "# round=1 at=" in out
    assert "# round=2 at=" in out
    assert out.count("decision=") == 2 * TOP
    # 第 1 轮全部 NEW，第 2 轮行情未变 → 全部 -
    assert out.count("change=NEW") == TOP
    assert out.count("change=-") == TOP


def test_loop_round_error_does_not_abort(capsys: pytest.CaptureFixture[str]) -> None:
    """循环模式单轮失败（排名连挂 3 次）记 stderr 后继续下一轮。"""
    calls: list[float] = []

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--loop-hours", "0.5", "--max-rounds", "2"],
        transport=_FakeTransport(fail_rank_calls=DEFAULT_ATTEMPTS),
        sleep=calls.append,
    )

    captured = capsys.readouterr()
    assert code == 0
    assert calls == [1800.0]
    assert "# round=1 error=" in captured.err
    assert "# round=2 at=" in captured.out
    assert captured.out.count("decision=") == TOP


def test_all_failed_rounds_exit_input_error(capsys: pytest.CaptureFixture[str]) -> None:
    """循环模式全部轮都失败才返回 2（且不输出假的行）。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--loop-hours", "0.5", "--max-rounds", "2"],
        transport=_FakeTransport(fail_rank_calls=DEFAULT_ATTEMPTS * 2),
        sleep=lambda _: None,
    )

    captured = capsys.readouterr()
    assert code == EXIT_INPUT_ERROR
    assert captured.out == ""
    assert "# round=2 error=" in captured.err


def test_single_error_exits_input_error(capsys: pytest.CaptureFixture[str]) -> None:
    """单次模式错误仍 exit 2。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_FakeTransport(fail_rank_calls=DEFAULT_ATTEMPTS),
        sleep=lambda _: None,
    )

    captured = capsys.readouterr()
    assert code == EXIT_INPUT_ERROR
    assert captured.out == ""
    assert "fake: 排名挂" in captured.err


def test_state_file_roundtrip_marks_new_then_unchanged(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """`--state` 跨进程记忆：首轮全 `NEW`，第二轮行情未变 → 全 `-`，轮号递增。"""
    state = tmp_path / "watch_us.json"
    args = ["--top", str(TOP), "--sleep", "0", "--state", str(state)]

    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0
    first = capsys.readouterr().out
    payload = json.loads(state.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["round"] == 1
    assert set(payload["decisions"]) == {"AAPL", "MSFT", "JPM"}
    assert first.count("change=NEW") == TOP

    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0
    second = capsys.readouterr().out
    assert json.loads(state.read_text(encoding="utf-8"))["round"] == SECOND_ROUND
    assert second.count("change=-") == TOP
    assert "change=NEW" not in second


def test_state_file_marks_transition_from_previous_decision(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """状态文件里上一轮决策与本轮不同 → 标 `TO_<本轮 decision>`（其余不变行仍是 `-`）。"""
    state = tmp_path / "watch_us.json"
    args = ["--top", str(TOP), "--sleep", "0", "--state", str(state)]
    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0
    payload = json.loads(state.read_text(encoding="utf-8"))
    current = payload["decisions"]["AAPL"]
    payload["decisions"]["AAPL"] = (
        "NO_TRADE" if current != "NO_TRADE" else "WAIT_CONFIRMATION"
    )
    state.write_text(json.dumps(payload), encoding="utf-8")
    capsys.readouterr()

    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0

    out = capsys.readouterr().out
    expected = "TO_TRADE" if current == "TRADE" else f"TO_{current}"
    assert f"change={expected}" in out
    assert out.count("change=-") == TOP - 1


@pytest.mark.parametrize(
    "payload",
    [
        "{not json",
        "[]",
        json.dumps({"version": 2, "round": 1, "decisions": {}}),
        json.dumps({"version": 1, "round": True, "decisions": {}}),
        json.dumps({"version": 1, "round": 1, "decisions": {"AAPL": 1}}),
    ],
)
def test_invalid_state_payloads_are_rejected(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, payload: str
) -> None:
    """坏状态文件启动即 exit 2（不能静默当空态）。"""
    state = tmp_path / "watch_us.json"
    state.write_text(payload, encoding="utf-8")

    code = scan.main(
        ["--top", str(TOP), "--state", str(state)],
        transport=_FakeTransport(),
        sleep=lambda _: None,
    )

    assert code == EXIT_INPUT_ERROR
    assert "state" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ["--loop-hours", "-0.5"],
        ["--max-rounds", "-1"],
        ["--loop-hours", "1", "--json"],
        ["--state", "   "],
    ],
)
def test_invalid_loop_options_are_rejected(
    capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    """`--loop-hours<0` / `--max-rounds<0` / 循环+`--json` 互斥 / 空 `--state` → exit 2。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", *extra],
        transport=_FakeTransport(),
        sleep=lambda _: None,
    )

    assert code == EXIT_INPUT_ERROR
    assert capsys.readouterr().err.strip() != ""


@pytest.mark.parametrize(
    ("previous", "decision", "expected"),
    [
        (None, "WAIT_CONFIRMATION", "NEW"),
        ("WAIT_CONFIRMATION", "WAIT_CONFIRMATION", "-"),
        ("WAIT_CONFIRMATION", "TRADE", "TO_TRADE"),
        ("TRADE", "TRADE", "-"),
        ("TRADE", "WAIT_CONFIRMATION", "TO_WAIT_CONFIRMATION"),
        ("WAIT_CONFIRMATION", "NO_TRADE", "TO_NO_TRADE"),
        ("ERROR", "WAIT_CONFIRMATION", "TO_WAIT_CONFIRMATION"),
        ("WAIT_CONFIRMATION", "ERROR", "TO_ERROR"),
    ],
)
def test_change_mark_transitions(
    previous: str | None, decision: str, expected: str
) -> None:
    """变化标记规则（同 8-3 D3）：NEW / - / TO_TRADE / TO_<decision>。"""
    assert scan._change_mark(previous, decision) == expected


def _trade_row() -> dict[str, object]:
    return {
        "rank": 1,
        "symbol": "AAPL",
        "market": "NASDAQ",
        "name": "苹果",
        "market_cap_usd": 3.0e12,
        "decision": "TRADE",
        "direction": "LONG",
        "no_trade_reason": "-",
        "odds": 2.1,
        "reward_risk": "1.80",
        "fuel": "volume_profile(proxy)",
        "gex": "n/a",
        "etf": "n/a",
        "macro": "n/a",
        "funding": "n/a",
        "bars_src": "eastmoney",
        "change": "-",
    }


def test_trade_transition_emits_alert() -> None:
    """`WAIT_CONFIRMATION → TRADE` 必须标 `TO_TRADE` 并打 `# ALERT`（同 8-3 D3）。"""
    row = _trade_row()

    outcome = scan._apply_changes([row], {"AAPL": "WAIT_CONFIRMATION"})

    assert row["change"] == "TO_TRADE"
    assert outcome.changed == 1
    assert outcome.previous == {"AAPL": "TRADE"}
    text = scan._render(outcome, round_no=2, at="2026-12-18T09:00:00Z")
    assert "# ALERT: AAPL WAIT_CONFIRMATION -> TRADE direction=LONG" in text
    assert "odds=2.1 rr=1.80" in text
    assert "# scanned=1 ok=1 error=0 trade=1 round=2 changed=1" in text


def test_trade_unchanged_does_not_alert() -> None:
    """已经是 TRADE 的标的下一轮仍 TRADE：不重复告警（`change=-`）。"""
    row = _trade_row()

    outcome = scan._apply_changes([row], {"AAPL": "TRADE"})

    assert row["change"] == "-"
    assert outcome.alerts == ()
    assert outcome.changed == 0


# —— 日线双源：东财优先 / 腾讯降级（D10） ————————————————————————————————


def test_fallback_to_tencent_when_eastmoney_fails(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """auto 模式：东财 kline 失败 → 自动降级腾讯，行标 `bars_src=tencent`（其余仍 eastmoney）。"""
    transport = _FakeTransport(em_fail_symbols=("AAPL",))

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"], transport=transport, sleep=lambda _: None
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "decision=ERROR" not in out
    assert out.count("decision=") == TOP
    assert out.count("bars_src=tencent") == 1
    assert out.count("bars_src=eastmoney") == TOP - 1
    assert any(url == TENCENT_URL for url, _ in transport.calls)


def test_bars_source_tencent_skips_eastmoney_kline(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`--bars-source tencent`：根本不打东财 kline（限流时用），全部走腾讯。"""
    transport = _FakeTransport()

    code = scan.main(
        ["--top", "1", "--sleep", "0", "--bars-source", "tencent"],
        transport=transport,
        sleep=lambda _: None,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert out.count("bars_src=tencent") == 1
    assert all(url != DEFAULT_KLINE_URL for url, _ in transport.calls)


def test_bars_source_eastmoney_does_not_fallback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`--bars-source eastmoney`：东财失败直接 ERROR，不降级腾讯。"""
    transport = _FakeTransport(em_fail_symbols=("MSFT",))

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--bars-source", "eastmoney"],
        transport=transport,
        sleep=lambda _: None,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "decision=ERROR" in out
    assert "fake: kline 挂掉 MSFT" in out
    assert all(url != TENCENT_URL for url, _ in transport.calls)


def test_dual_source_failure_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    """双源都失败：ERROR 行里写清两个来源各自的失败原因。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_FakeTransport(fail_symbols=("MSFT",)),
        sleep=lambda _: None,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "日线双源失败" in out
    assert "东财=" in out
    assert "腾讯=" in out


def test_invalid_bars_source_is_rejected() -> None:
    """未知 `--bars-source` 由 argparse 拒绝（exit 2）。"""
    with pytest.raises(SystemExit) as excinfo:
        scan.main(
            ["--top", str(TOP), "--bars-source", "yahoo"],
            transport=_FakeTransport(),
            sleep=lambda _: None,
        )
    assert excinfo.value.code == EXIT_INPUT_ERROR
