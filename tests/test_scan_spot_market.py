"""卡 8-2：`scripts/scan_spot_market.py` —— 市值 Top-N 多空快照扫描（离线替身，不发真实请求）。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from scripts import scan_spot_market as scan
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import DEFAULT_ATTEMPTS

HOUR_MS = 3_600_000
BASE_MS = 1_700_000_000_000
BARS = 220
TOP = 3
EXIT_INPUT_ERROR = 2
# 线下替身里的市值榜：混入稳定币（USDT）、包装币（WBTC）、Binance 没上的 XMR、坏行（None）
COINLORE_PAYLOAD: dict[str, Any] = {
    "data": [
        {"symbol": "BTC", "market_cap_usd": "1000000000000"},
        {"symbol": "USDT", "market_cap_usd": "900000000000"},
        {"symbol": "ETH", "market_cap_usd": "500000000000"},
        {"symbol": "XMR", "market_cap_usd": "400000000000"},
        {"symbol": "WBTC", "market_cap_usd": "300000000000"},
        {"symbol": "SOL", "market_cap_usd": "200000000000"},
        {"symbol": "BAD", "market_cap_usd": None},
    ]
}
BINANCE_SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")


def _klines() -> list[list[Any]]:
    rows: list[list[Any]] = []
    for index in range(BARS):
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


class _FakeTransport:
    """按 URL 分发的离线替身；可指定某些 symbol 的 klines 失败。"""

    def __init__(
        self,
        *,
        coinlore: Any = None,
        tickers: tuple[str, ...] = BINANCE_SYMBOLS,
        fail_symbols: tuple[str, ...] = (),
    ) -> None:
        self._coinlore = COINLORE_PAYLOAD if coinlore is None else coinlore
        self._tickers = tickers
        self._fail = set(fail_symbols)
        self.urls: list[str] = []

    def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
        self.urls.append(url)
        if url == scan.COINLORE_URL:
            return self._coinlore
        if url == scan.BINANCE_EXCHANGE_INFO_URL:
            return {
                "symbols": [
                    *(
                        {"symbol": symbol, "status": "TRADING", "quoteAsset": "USDT"}
                        for symbol in self._tickers
                    ),
                    # 停牌（2026-12-18 首次扫描踩到的 XMRUSDT：status=BREAK）
                    {"symbol": "XMRUSDT", "status": "BREAK", "quoteAsset": "USDT"},
                    # 非 USDT 计价（BTCFDUSD 之类不该混进来）
                    {"symbol": "BTCFDUSD", "status": "TRADING", "quoteAsset": "FDUSD"},
                ]
            }
        if url.endswith("/klines"):
            symbol = str(params["symbol"])
            if symbol in self._fail:
                raise DataSourceError(f"fake: klines 挂掉 {symbol}")
            return _klines()
        raise DataSourceError(f"unexpected url: {url}")


def _selected(top: int = scan.DEFAULT_TOP, **kwargs: Any) -> list[scan.Candidate]:
    transport = _FakeTransport(**kwargs)
    return scan.select_candidates(
        scan.fetch_market_caps(transport),
        scan.fetch_binance_symbols(transport),
        top=top,
    )


def test_select_filters_stables_wrappers_and_unlisted() -> None:
    """稳定币（USDT）、包装币（WBTC）、Binance 没上的（XMR）都要被剔除；坏行跳过。"""
    assert [item.pair for item in _selected()] == ["BTCUSDT", "ETHUSDT", "SOLUSDT"]


def test_select_sorted_by_market_cap_desc() -> None:
    """输出顺序必须按市值降序（不是输入顺序）。"""
    caps = [("SOL", 200.0), ("BTC", 1000.0), ("ETH", 500.0)]
    symbols = frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT"})

    selected = scan.select_candidates(caps, symbols, top=scan.DEFAULT_TOP)

    assert [item.base for item in selected] == ["BTC", "ETH", "SOL"]


def test_select_respects_top() -> None:
    """`--top` 截断：只取前 N 个合格候选。"""
    assert [item.pair for item in _selected(top=2)] == ["BTCUSDT", "ETHUSDT"]


def test_bad_coinlore_payload_is_rejected() -> None:
    """排名源返回坏结构必须报错（不能静默扫 0 个）。"""
    transport = _FakeTransport(coinlore={"data": "not-a-list"})

    with pytest.raises(DataSourceError):
        scan.fetch_market_caps(transport)


def test_non_trading_or_non_usdt_symbols_are_excluded() -> None:
    """停牌（status=BREAK，如 XMRUSDT）与非 USDT 计价（BTCFDUSD）都不算「可交易」。"""
    transport = _FakeTransport()

    symbols = scan.fetch_binance_symbols(transport)

    assert "BTCUSDT" in symbols
    assert "XMRUSDT" not in symbols
    assert "BTCFDUSD" not in symbols


def test_scan_prints_decision_and_mcap(capsys: pytest.CaptureFixture[str]) -> None:
    """正常路径：每行带 `decision=` 与 `mcap=`；缺数据如实标注。"""
    transport = _FakeTransport()

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"], transport=transport, sleep=lambda _: None
    )

    out = capsys.readouterr().out
    assert code == 0
    assert out.count("decision=") == TOP
    assert out.count("mcap=") >= TOP
    assert "funding=n/a" in out
    assert "macro=n/a" in out
    assert "fuel=volume_profile(proxy)" in out


def test_error_symbol_does_not_abort_scan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """单个 symbol 的 klines 挂掉：该行记 `decision=ERROR`，其余行照常、exit 仍 0。"""
    transport = _FakeTransport(fail_symbols=("ETHUSDT",))

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"], transport=transport, sleep=lambda _: None
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "decision=ERROR" in out
    assert "error=1" in out
    assert out.count("decision=") == TOP


def test_json_output_rows_have_fields(capsys: pytest.CaptureFixture[str]) -> None:
    """`--json` 输出是行数组，字段齐全（便于下游挑单）。"""
    transport = _FakeTransport()

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--json"],
        transport=transport,
        sleep=lambda _: None,
    )

    rows = json.loads(capsys.readouterr().out)
    assert code == 0
    assert [row["symbol"] for row in rows] == ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    for key in (
        "decision",
        "direction",
        "no_trade_reason",
        "odds",
        "reward_risk",
        "fuel",
        "funding",
        "macro",
    ):
        assert key in rows[0]


def test_too_few_bars_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    """`--bars` 低于 MIN_BARS（200）直接报错，不拿不够的样本硬跑。"""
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


# —— 卡 8-3：已收盘 K 线 / 轮询 / 状态落盘 / 告警 ————————————————————————————

# 形成中那根 K 线的收盘价标记（必须被丢弃，不能出现在判定样本里）
FORMING_CLOSE = 999.0
# 状态文件里第二轮（跨进程调用第二次）的轮号
SECOND_ROUND = 2


class _SeriesTransport(_FakeTransport):
    """klines 固定返回给定数据集（用于形成中 K 线 / 已收盘不足的用例）。"""

    def __init__(self, rows: list[list[Any]]) -> None:
        super().__init__()
        self._rows = rows

    def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
        if url.endswith("/klines"):
            self.urls.append(url)
            return self._rows
        return super().get_raw(url, params=params, headers=headers)


class _FlakyCoinLoreTransport(_FakeTransport):
    """CoinLore 前 ``fail_calls`` 次调用全抛错；``fetch_json`` 重试 ``DEFAULT_ATTEMPTS`` 次 → 1 轮失败 = 3 次。"""

    def __init__(self, *, fail_calls: int) -> None:
        super().__init__()
        self._fail_calls = fail_calls
        self._calls = 0

    def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
        if url == scan.COINLORE_URL:
            self._calls += 1
            if self._calls <= self._fail_calls:
                raise DataSourceError("fake: coinlore 挂了")
        return super().get_raw(url, params=params, headers=headers)


def _series(count: int, *, last_close: float | None = None) -> list[list[Any]]:
    """从 ``BASE_MS`` 起每小时一根的 K 线；``last_close`` 给最后一根打标记。"""
    rows: list[list[Any]] = []
    for index in range(count):
        price = 100.0 + 0.05 * index
        close = price + 0.1 if last_close is None or index < count - 1 else last_close
        rows.append(
            [
                BASE_MS + index * HOUR_MS,
                f"{price}",
                f"{price + 0.4}",
                f"{price - 0.4}",
                f"{close}",
                "10.0",
            ]
        )
    return rows


def _clock_at(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def test_bars_drops_forming_candle() -> None:
    """最后一根还没收盘（open + 1h > now）必须丢弃：判定用上一根已收盘的（卡 8-3 D2）。"""
    rows = _series(BARS + 1, last_close=FORMING_CLOSE)
    now_ms = BASE_MS + BARS * HOUR_MS + 14 * 60_000
    context = scan.ScanContext(
        transport=_SeriesTransport(rows), interval="1h", bars=BARS, now_ms=now_ms
    )

    bars = scan._bars("BTCUSDT", context)

    assert len(bars) == BARS
    assert bars[-1].close != FORMING_CLOSE
    assert bars[-1].close == pytest.approx(float(rows[BARS - 1][4]))


def test_bars_rejects_insufficient_closed_bars() -> None:
    """已收盘不足 `bars` 根必须报错（不拿残缺样本硬跑，卡 8-3 D2）。"""
    rows = _series(BARS)
    now_ms = BASE_MS + (BARS - 1) * HOUR_MS + 10 * 60_000
    context = scan.ScanContext(
        transport=_SeriesTransport(rows), interval="1h", bars=BARS, now_ms=now_ms
    )

    with pytest.raises(SnapshotValidationError):
        scan._bars("BTCUSDT", context)


def test_forming_candle_marks_symbol_error(capsys: pytest.CaptureFixture[str]) -> None:
    """只有 200 根且最后一根还在形成 → 已收盘 199 根不够 → 该 symbol 记 ERROR。"""
    rows = _series(scan.MIN_BARS)
    now_ms = BASE_MS + (scan.MIN_BARS - 1) * HOUR_MS + 10 * 60_000

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_SeriesTransport(rows),
        sleep=lambda _: None,
        clock=lambda: _clock_at(now_ms),
    )

    out = capsys.readouterr().out
    assert code == 0
    assert out.count("decision=ERROR") == TOP


def test_loop_hours_repeats_rounds_and_sleeps(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`--loop-hours` 循环 + `--max-rounds` 收敛；轮间 sleep 由替身记录（卡 8-3 D1）。"""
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
    """循环模式单轮失败（CoinLore 挂）记 stderr 后继续下一轮（卡 8-3 D3/§2）。"""
    calls: list[float] = []

    code = scan.main(
        ["--top", str(TOP), "--sleep", "0", "--loop-hours", "0.5", "--max-rounds", "2"],
        transport=_FlakyCoinLoreTransport(fail_calls=DEFAULT_ATTEMPTS),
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
        transport=_FlakyCoinLoreTransport(fail_calls=DEFAULT_ATTEMPTS * 2),
        sleep=lambda _: None,
    )

    captured = capsys.readouterr()
    assert code == EXIT_INPUT_ERROR
    assert captured.out == ""
    assert "# round=2 error=" in captured.err


def test_single_error_exits_input_error(capsys: pytest.CaptureFixture[str]) -> None:
    """单次模式错误仍 exit 2（保持 8-2 行为）。"""
    code = scan.main(
        ["--top", str(TOP), "--sleep", "0"],
        transport=_FlakyCoinLoreTransport(fail_calls=DEFAULT_ATTEMPTS),
        sleep=lambda _: None,
    )

    captured = capsys.readouterr()
    assert code == EXIT_INPUT_ERROR
    assert captured.out == ""
    assert "fake: coinlore 挂了" in captured.err


def test_state_file_roundtrip_marks_new_then_unchanged(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """`--state` 跨进程记忆：首轮全 `NEW`，第二轮行情未变 → 全 `-`，轮号递增（D4）。"""
    state = tmp_path / "watch.json"
    args = ["--top", str(TOP), "--sleep", "0", "--state", str(state)]

    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0
    first = capsys.readouterr().out
    payload = json.loads(state.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["round"] == 1
    assert set(payload["decisions"]) == {"BTCUSDT", "ETHUSDT", "SOLUSDT"}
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
    state = tmp_path / "watch.json"
    args = ["--top", str(TOP), "--sleep", "0", "--state", str(state)]
    assert scan.main(args, transport=_FakeTransport(), sleep=lambda _: None) == 0
    payload = json.loads(state.read_text(encoding="utf-8"))
    current = payload["decisions"]["BTCUSDT"]
    payload["decisions"]["BTCUSDT"] = (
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
        json.dumps({"version": 1, "round": 1, "decisions": {"BTCUSDT": 1}}),
    ],
)
def test_invalid_state_payloads_are_rejected(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, payload: str
) -> None:
    """坏状态文件启动即 exit 2（不能静默当空态，否则「丢记忆」会伪装成「没变化」）。"""
    state = tmp_path / "watch.json"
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
    """变化标记规则（卡 8-3 D3）：NEW / - / TO_TRADE / TO_<decision>。"""
    assert scan._change_mark(previous, decision) == expected


def _trade_row() -> dict[str, object]:
    return {
        "rank": 1,
        "symbol": "BTCUSDT",
        "market_cap_usd": 1.0e12,
        "decision": "TRADE",
        "direction": "LONG",
        "no_trade_reason": "-",
        "odds": 2.1,
        "reward_risk": "1.80",
        "fuel": "volume_profile(proxy)",
        "funding": "n/a",
        "macro": "n/a",
        "change": "-",
    }


def test_trade_transition_emits_alert() -> None:
    """`WAIT_CONFIRMATION → TRADE` 必须标 `TO_TRADE` 并打 `# ALERT`（卡 8-3 D3）。"""
    row = _trade_row()

    outcome = scan._apply_changes([row], {"BTCUSDT": "WAIT_CONFIRMATION"})

    assert row["change"] == "TO_TRADE"
    assert outcome.changed == 1
    assert outcome.previous == {"BTCUSDT": "TRADE"}
    text = scan._render(outcome, round_no=2, at="2026-12-18T09:00:00Z")
    assert "# ALERT: BTCUSDT WAIT_CONFIRMATION -> TRADE direction=LONG" in text
    assert "odds=2.1 rr=1.80" in text
    assert "# scanned=1 ok=1 error=0 trade=1 round=2 changed=1" in text


def test_trade_unchanged_does_not_alert() -> None:
    """已经是 TRADE 的币下一轮仍是 TRADE：不重复告警（`change=-`）。"""
    row = _trade_row()

    outcome = scan._apply_changes([row], {"BTCUSDT": "TRADE"})

    assert row["change"] == "-"
    assert outcome.alerts == ()
    assert outcome.changed == 0
