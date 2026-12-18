"""卡 8-2：`scripts/scan_spot_market.py` —— 市值 Top-N 多空快照扫描（离线替身，不发真实请求）。"""

from __future__ import annotations

import json
from typing import Any

import pytest

from scripts import scan_spot_market as scan
from structure_sentinel.services.sources import DataSourceError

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
