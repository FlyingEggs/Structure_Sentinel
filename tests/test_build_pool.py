"""卡 9-29：`scripts/build_pool.py` —— 三类取数 + 组装 + 落盘 + 退出码。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from scripts import build_pool as script
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.bars_pool import PoolEntry, parse_pool

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
STAMP = "2026-12-21T10:00:00Z"
# 避免裸数字触发 PLR2004
CRYPTO_TOP = 3
US_TOP = 7
OUTCOME_CRYPTO = script.FetchOutcome(
    entries=(PoolEntry(asset="crypto", symbol="BTCUSDT"),)
)
OUTCOME_US = script.FetchOutcome(
    entries=(PoolEntry(asset="us", symbol="NVDA", market=105),), skipped=2
)
OUTCOME_COMMODITY = script.FetchOutcome(
    entries=(PoolEntry(asset="commodity", symbol="RB"),),
    failures=("M: DataSourceError: boom",),
)
COINLORE_PAYLOAD: dict[str, object] = {
    "data": [
        {"symbol": "USDT", "market_cap_usd": "900"},
        {"symbol": "WBTC", "market_cap_usd": "800"},
        {"symbol": "XMR", "market_cap_usd": "700"},
        {"symbol": "eth", "market_cap_usd": "500"},
        {"symbol": "btc", "market_cap_usd": "1000"},
    ]
}
EXCHANGE_INFO: dict[str, object] = {
    "symbols": [
        {"symbol": "btcusdt", "status": "TRADING", "quoteAsset": "USDT"},
        {"symbol": "ETHUSDT", "status": "TRADING", "quoteAsset": "USDT"},
        {"symbol": "XMRUSDT", "status": "BREAK", "quoteAsset": "USDT"},
        {"symbol": "ETHBTC", "status": "TRADING", "quoteAsset": "BTC"},
        "junk",
    ]
}
RANK_PAYLOAD: dict[str, object] = {
    "data": {
        "diff": [
            {"f12": "nvda", "f13": 105, "f14": "NVIDIA", "f20": 3.0},
            {"f12": "IBM", "f13": 106, "f14": "IBM", "f20": 2.0},
            {"f12": "SPY", "f13": 107, "f14": "SPY", "f20": 1.0},
        ]
    }
}
WINDOW_ROWS = 20
GOOD_FUTURES_ROWS = [
    {
        "d": "2026-12-18",
        "o": "10",
        "h": "11",
        "l": "9",
        "c": "10",
        "v": "200000",
        "p": "300000",
    }
] * WINDOW_ROWS


class FakeRaw:
    """``JsonTransport`` 替身（CoinLore / exchangeInfo）。"""

    def __init__(self, payloads: Mapping[str, object]) -> None:
        self._payloads = dict(payloads)
        self.urls: list[str] = []

    def get_raw(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any:
        self.urls.append(url)
        for key, value in self._payloads.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise DataSourceError(f"没有配置响应：{url}")


class FakeUsPort:
    """东财排名端口替身（``get_json``）。"""

    def __init__(self, payload: object) -> None:
        self._payload = payload
        self.calls: list[dict[str, str]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.calls.append(dict(params))
        if isinstance(self._payload, Exception):
            raise self._payload
        if not isinstance(self._payload, Mapping):
            raise DataSourceError("不是对象")
        return self._payload


class FakeText:
    """新浪期货文本端口替身（``get_text``；按 ``params['symbol']`` 分发）。"""

    def __init__(self, texts: Mapping[str, str]) -> None:
        self._texts = dict(texts)
        self.symbols: list[str] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        symbol = params.get("symbol", "")
        self.symbols.append(symbol)
        for key, value in self._texts.items():
            if key in symbol:
                if isinstance(value, Exception):
                    raise value
                return value
        raise DataSourceError(f"没有配置响应：{symbol}")


def _jsonp(rows: list[dict[str, str]]) -> str:
    return "var _X=(" + json.dumps(rows) + ");"


# --------------------------------------------------------------------- coinlore


def test_market_caps_sorts_desc_and_skips_bad_rows() -> None:
    transport = FakeRaw(
        {
            "coinlore": {
                "data": [
                    {"symbol": "btc", "market_cap_usd": "100"},
                    {"symbol": " eth ", "market_cap_usd": "300"},
                    {"symbol": "", "market_cap_usd": "5"},
                    {"symbol": "X", "market_cap_usd": None},
                    {"symbol": "Y", "market_cap_usd": "abc"},
                    {"symbol": "Z", "market_cap_usd": "0"},
                    "junk",
                ]
            }
        }
    )

    ranked = script.market_caps(transport)

    assert ranked == [("ETH", 300.0), ("BTC", 100.0)]
    assert transport.urls == [script.COINLORE_URL]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "coinlore.tickers 必须是 JSON 对象"),
        ({"data": "x"}, "coinlore.tickers.data 必须是数组"),
        ({"data": []}, "coinlore.tickers.data 为空或没有可用市值"),
    ],
)
def test_market_caps_rejects_bad_envelopes(payload: object, message: str) -> None:
    with pytest.raises(DataSourceError, match=message):
        script.market_caps(FakeRaw({"coinlore": payload}))


def test_trading_symbols_keeps_trading_usdt_only() -> None:
    transport = FakeRaw({"exchangeInfo": EXCHANGE_INFO})

    assert script.trading_symbols(transport) == frozenset({"BTCUSDT", "ETHUSDT"})
    assert transport.urls == [script.BINANCE_EXCHANGE_INFO_URL]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "binance.exchangeInfo 必须是 JSON 对象"),
        ({"symbols": "x"}, "binance.exchangeInfo.symbols 必须是数组"),
    ],
)
def test_trading_symbols_rejects_bad_envelopes(payload: object, message: str) -> None:
    with pytest.raises(DataSourceError, match=message):
        script.trading_symbols(FakeRaw({"exchangeInfo": payload}))


def test_fetch_crypto_selects_top_from_both_sources() -> None:
    transport = FakeRaw({"coinlore": COINLORE_PAYLOAD, "exchangeInfo": EXCHANGE_INFO})

    outcome = script.fetch_crypto(top=2, transport=transport)

    assert outcome.entries == (
        PoolEntry(asset="crypto", symbol="BTCUSDT"),
        PoolEntry(asset="crypto", symbol="ETHUSDT"),
    )
    assert outcome.skipped == 0
    assert outcome.failures == ()


# -------------------------------------------------------------------------- us


def test_fetch_us_maps_rankings_with_market() -> None:
    port = FakeUsPort(RANK_PAYLOAD)

    outcome = script.fetch_us(top=2, transport=port)

    assert outcome.entries == (
        PoolEntry(asset="us", symbol="NVDA", market=105),
        PoolEntry(asset="us", symbol="IBM", market=106),
    )
    assert outcome.skipped == 0
    assert port.calls[0]["fid"] == "f20"


def test_fetch_us_propagates_rank_failure() -> None:
    with pytest.raises(DataSourceError, match="boom"):
        script.fetch_us(top=2, transport=FakeUsPort(DataSourceError("boom")))


# ------------------------------------------------------------------- commodity


def test_fetch_commodity_selects_codes_and_records_failures() -> None:
    transport = FakeText({"RB0": _jsonp(GOOD_FUTURES_ROWS)})
    sleeps: list[float] = []

    outcome = script.fetch_commodity(
        top=20,
        window=WINDOW_ROWS,
        min_oi=100000.0,
        min_volume=100000.0,
        sort_by="oi",
        transport=transport,
        sleep=sleeps.append,
        pause_s=0.5,
    )

    assert outcome.entries == (PoolEntry(asset="commodity", symbol="RB"),)
    assert len(outcome.failures) == len(script.CANDIDATE_CODES) - 1
    assert outcome.failures[0].startswith("M: DataSourceError:")
    assert sleeps == [0.5] * (len(script.CANDIDATE_CODES) - 1)
    assert transport.symbols[0] == "RB0"


def test_fetch_commodity_all_failed_returns_empty_entries() -> None:
    transport = FakeText({})

    outcome = script.fetch_commodity(
        top=20,
        window=WINDOW_ROWS,
        min_oi=100000.0,
        min_volume=100000.0,
        sort_by="oi",
        transport=transport,
    )

    assert outcome.entries == ()
    assert len(outcome.failures) == len(script.CANDIDATE_CODES)


def test_fetch_commodity_short_history_counts_as_failure() -> None:
    transport = FakeText({"RB0": _jsonp(GOOD_FUTURES_ROWS[:2])})

    outcome = script.fetch_commodity(
        top=20,
        window=WINDOW_ROWS,
        min_oi=100000.0,
        min_volume=100000.0,
        sort_by="oi",
        transport=transport,
    )

    assert outcome.entries == ()
    assert outcome.failures[0].startswith("RB: SnapshotValidationError:")


# ------------------------------------------------------------------------- main


def _invoke(
    argv: list[str],
    *,
    crypto: script.FetchOutcome = OUTCOME_CRYPTO,
    us: script.FetchOutcome = OUTCOME_US,
    commodity: script.FetchOutcome = OUTCOME_COMMODITY,
) -> int:
    return script.main(
        argv,
        crypto_fetch=lambda: crypto,
        us_fetch=lambda: us,
        commodity_fetch=lambda: commodity,
        clock=lambda: NOW,
        sleep=lambda _seconds: None,
    )


def test_main_writes_pool_and_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool_path = tmp_path / "pool" / "watchlist.json"
    report_path = tmp_path / "report.md"

    rc = _invoke(["--out", str(pool_path), "--report", str(report_path)])

    assert rc == script.EXIT_OK
    payload = json.loads(pool_path.read_text(encoding="utf-8"))
    assert payload == {
        "version": 1,
        "generated_at": STAMP,
        "assets": {
            "crypto": [{"symbol": "BTCUSDT"}],
            "us": [{"symbol": "NVDA", "market": 105}],
            "commodity": [{"symbol": "RB"}],
        },
    }
    assert parse_pool(payload)
    report = report_path.read_text(encoding="utf-8")
    assert report.endswith("\n")
    assert "| us | 200 | 1 | 2 |" in report
    assert "- M: DataSourceError: boom" in report
    assert capsys.readouterr().out == report
    assert list(tmp_path.rglob("*.tmp")) == []


def test_main_json_writes_and_prints_pool(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool_path = tmp_path / "watchlist.json"

    rc = _invoke(["--out", str(pool_path), "--json"])

    assert rc == script.EXIT_OK
    text = pool_path.read_text(encoding="utf-8")
    assert capsys.readouterr().out == text
    assert json.loads(text)["generated_at"] == STAMP


def test_main_dry_run_prints_report_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool_path = tmp_path / "watchlist.json"
    report_path = tmp_path / "report.md"

    rc = _invoke(["--out", str(pool_path), "--report", str(report_path), "--dry-run"])

    assert rc == script.EXIT_OK
    assert not pool_path.exists()
    assert not report_path.exists()
    assert "## 一、计数" in capsys.readouterr().out


def test_main_skips_class_with_zero_top(tmp_path: Path) -> None:
    def _boom() -> script.FetchOutcome:
        raise AssertionError("0 = 跳过，不应调用 fetcher")

    pool_path = tmp_path / "watchlist.json"
    rc = script.main(
        [
            "--crypto-top",
            "0",
            "--us-top",
            "2",
            "--commodity-top",
            "0",
            "--out",
            str(pool_path),
        ],
        crypto_fetch=_boom,
        us_fetch=lambda: OUTCOME_US,
        commodity_fetch=_boom,
        clock=lambda: NOW,
        sleep=lambda _seconds: None,
    )

    assert rc == script.EXIT_OK
    assert list(json.loads(pool_path.read_text(encoding="utf-8"))["assets"]) == ["us"]


def test_main_empty_pool_returns_1_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = script.FetchOutcome(entries=())
    pool_path = tmp_path / "watchlist.json"

    rc = _invoke(["--out", str(pool_path)], crypto=empty, us=empty, commodity=empty)

    assert rc == script.EXIT_EMPTY
    assert not pool_path.exists()
    assert "三类都为空" in capsys.readouterr().err


def test_main_fetch_exception_returns_1_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool_path = tmp_path / "watchlist.json"

    def _boom() -> script.FetchOutcome:
        raise DataSourceError("us boom")

    rc = script.main(
        ["--out", str(pool_path), "--crypto-top", "0", "--commodity-top", "0"],
        us_fetch=_boom,
        clock=lambda: NOW,
        sleep=lambda _seconds: None,
    )

    assert rc == script.EXIT_EMPTY
    assert not pool_path.exists()
    assert "DataSourceError: us boom" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (("--crypto-top", "-1"), "--crypto-top 不能为负"),
        (("--us-top", "-1"), "--us-top 不能为负"),
        (("--commodity-top", "-1"), "--commodity-top 不能为负"),
        (
            ("--crypto-top", "0", "--us-top", "0", "--commodity-top", "0"),
            "三类都跳过（--crypto-top/--us-top/--commodity-top 至少一个 > 0）",
        ),
        (("--window", "0"), "--window 必须 ≥ 1"),
        (("--min-oi", "-1"), "--min-oi 不能为负"),
        (("--min-volume", "-1"), "--min-volume 不能为负"),
        (("--sleep", "-1"), "--sleep 不能为负"),
    ],
)
def test_main_rejects_bad_args(
    capsys: pytest.CaptureFixture[str], extra: tuple[str, ...], message: str
) -> None:
    rc = _invoke(list(extra))

    assert rc == script.EXIT_INPUT_ERROR
    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""


def test_main_uses_default_fetchers_with_parsed_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}
    sleep_calls: list[float] = []

    def _fake_crypto(*, top: int) -> script.FetchOutcome:
        seen["crypto"] = top
        return OUTCOME_CRYPTO

    def _fake_us(*, top: int) -> script.FetchOutcome:
        seen["us"] = top
        return OUTCOME_US

    def _fake_commodity(**kwargs: object) -> script.FetchOutcome:
        seen["commodity"] = kwargs
        return OUTCOME_COMMODITY

    monkeypatch.setattr(script, "fetch_crypto", _fake_crypto)
    monkeypatch.setattr(script, "fetch_us", _fake_us)
    monkeypatch.setattr(script, "fetch_commodity", _fake_commodity)

    rc = script.main(
        [
            "--crypto-top",
            str(CRYPTO_TOP),
            "--us-top",
            str(US_TOP),
            "--commodity-top",
            "5",
            "--window",
            "9",
            "--min-oi",
            "1.5",
            "--min-volume",
            "2.5",
            "--sort",
            "volume",
            "--sleep",
            "0.25",
            "--out",
            str(tmp_path / "watchlist.json"),
        ],
        clock=lambda: NOW,
        sleep=sleep_calls.append,
    )

    assert rc == script.EXIT_OK
    assert seen["crypto"] == CRYPTO_TOP
    assert seen["us"] == US_TOP
    kwargs = seen["commodity"]
    assert isinstance(kwargs, dict)
    assert {key: value for key, value in kwargs.items() if key != "sleep"} == {
        "top": 5,
        "window": 9,
        "min_oi": 1.5,
        "min_volume": 2.5,
        "sort_by": "volume",
        "pause_s": 0.25,
    }
    assert "sleep" in kwargs


def test_main_snapshot_error_from_build_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool_path = tmp_path / "watchlist.json"
    broken = script.FetchOutcome(entries=(PoolEntry(asset="us", symbol="NVDA"),))

    rc = _invoke(
        ["--out", str(pool_path), "--crypto-top", "0", "--commodity-top", "0"],
        us=broken,
    )

    assert rc == script.EXIT_EMPTY
    assert not pool_path.exists()
    assert "bars_pool.assets.us[0].market" in capsys.readouterr().err
