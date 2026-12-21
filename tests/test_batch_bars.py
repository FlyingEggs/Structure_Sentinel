"""卡 9-28：`scripts/batch_bars.py` —— 并发抓取 + 缓存 + 缺口/过期 + manifest。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import pytest

from scripts import batch_bars as script
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.bars_pool import BarPoint, PoolEntry, dump_bars
from structure_sentinel.services.bars_provider import FetchResult

NOW = datetime(2026, 12, 21, 0, 10, tzinfo=timezone.utc)
BAR_A = BarPoint("2026-12-18", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_B = BarPoint("2026-12-19", 1.5, 2.5, 1.0, 2.0, 20.0)
BAR_A_NEW = BarPoint("2026-12-18", 1.0, 9.0, 0.5, 9.0, 30.0)
OK_RESULT = FetchResult(bars=(BAR_A,), source="eastmoney", failures=())
# 避免裸数字触发 PLR2004
TWO = 2
THREE = 3


class FakeFetch:
    """可编程取数器：按 ``(asset, symbol)`` 返回结果 / 抛错；记录收到的条目。"""

    def __init__(
        self,
        results: dict[tuple[str, str], FetchResult | Exception] | None = None,
    ) -> None:
        self._results = dict(results or {})
        self.entries: list[PoolEntry] = []

    def __call__(self, entry: PoolEntry, *, count: int, now: datetime) -> FetchResult:
        self.entries.append(entry)
        value = self._results.get((entry.asset, entry.symbol), OK_RESULT)
        if isinstance(value, Exception):
            raise value
        return value


class FetchLike(Protocol):
    """取数器形状（``FakeFetch`` / ``Flaky`` 都满足）。"""

    def __call__(
        self, entry: PoolEntry, *, count: int, now: datetime
    ) -> FetchResult: ...


def _run(
    *args: str,
    fetch: FetchLike | None = None,
    sleeps: list[float] | None = None,
    monotonic: float = 0.0,
) -> int:
    argv = list(args)
    if "--min-interval-ms" not in argv:
        argv = [*argv, "--min-interval-ms", "0"]
    recorded = sleeps if sleeps is not None else []
    return script.main(
        argv,
        fetch=fetch if fetch is not None else FakeFetch(),
        clock=lambda: NOW,
        sleep=recorded.append,
        monotonic=lambda: monotonic,
    )


def _cache(out_dir: Path, asset: str, symbol: str) -> Path:
    return out_dir / asset / f"{symbol}.json"


def _seed(
    path: Path, entry: PoolEntry, bars: tuple[BarPoint, ...], fetched_at: str
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        dump_bars(entry, bars, source="eastmoney", fetched_at=fetched_at),
        encoding="utf-8",
    )


# ------------------------------------------------------------------ 单品种 / 输出形态


def test_main_single_us_symbol_writes_cache_and_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out_dir = tmp_path / "bars"
    manifest = tmp_path / "reports" / "manifest.json"
    fetch = FakeFetch()

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(out_dir),
        "--out",
        str(manifest),
        "--json",
        fetch=fetch,
    )

    assert rc == 0
    assert fetch.entries == [PoolEntry(asset="us", symbol="NVDA", market=105)]
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert cached["asset"] == "us"
    assert cached["symbol"] == "NVDA"
    assert cached["source"] == "eastmoney"
    assert cached["fetched_at"] == "2026-12-21T00:10:00Z"
    assert cached["count"] == 1
    assert cached["first"] == "2026-12-18"
    assert cached["bars"] == [
        {
            "date": "2026-12-18",
            "open": 1.0,
            "high": 2.0,
            "low": 0.5,
            "close": 1.5,
            "volume": 10.0,
        }
    ]
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    assert payload == {
        "generated_at": "2026-12-21T00:10:00Z",
        "as_of": "2026-12-21",
        "ok": 1,
        "failed": 0,
        "pool_size": 1,
        "rows": [
            {
                "asset": "us",
                "bars": 1,
                "error": None,
                "first": "2026-12-18",
                "last": "2026-12-18",
                "missing_count": 0,
                "missing_dates": [],
                "missing_more": 0,
                "source": "eastmoney",
                "stale_days": 3,
                "status": "OK",
                "symbol": "NVDA",
            }
        ],
    }
    assert json.loads(capsys.readouterr().out) == payload
    assert list(tmp_path.rglob("*.tmp")) == []


def test_main_table_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = _run("--asset", "us", "--symbols", "NVDA", "--out-dir", str(tmp_path / "bars"))

    assert rc == 0
    assert capsys.readouterr().out.splitlines() == [
        "asset symbol status bars first last gaps stale source error",
        "us NVDA OK 1 2026-12-18 2026-12-18 0 3 eastmoney -",
    ]


# ---------------------------------------------------------------- 缓存 / 强制 / 合并


def test_main_skips_network_when_cache_is_fresh_today(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (BAR_A,),
        "2026-12-21T00:00:00Z",
    )
    fetch = FakeFetch()

    rc = _run(
        "--asset", "us", "--symbols", "NVDA", "--out-dir", str(out_dir), fetch=fetch
    )

    assert rc == 0
    assert fetch.entries == []


def test_main_force_refetches_and_merges(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (BAR_A,),
        "2026-12-21T00:00:00Z",
    )
    fetch = FakeFetch(
        {("us", "NVDA"): FetchResult(bars=(BAR_B,), source="tencent", failures=())}
    )

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(out_dir),
        "--force",
        fetch=fetch,
    )

    assert rc == 0
    assert len(fetch.entries) == 1
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert [bar["date"] for bar in cached["bars"]] == ["2026-12-18", "2026-12-19"]
    assert cached["source"] == "tencent"
    assert cached["fetched_at"] == "2026-12-21T00:10:00Z"


def test_main_merges_new_bars_with_stale_cache(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (BAR_A,),
        "2026-12-20T00:00:00Z",
    )
    fetch = FakeFetch(
        {
            ("us", "NVDA"): FetchResult(
                bars=(BAR_A_NEW,), source="eastmoney", failures=()
            )
        }
    )

    rc = _run(
        "--asset", "us", "--symbols", "NVDA", "--out-dir", str(out_dir), fetch=fetch
    )

    assert rc == 0
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert cached["count"] == 1
    assert cached["bars"][0]["close"] == BAR_A_NEW.close
    assert cached["fetched_at"] == "2026-12-21T00:10:00Z"


def test_main_trims_merged_bars_to_count(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    fetch = FakeFetch(
        {
            ("us", "NVDA"): FetchResult(
                bars=(BAR_A, BAR_B), source="eastmoney", failures=()
            )
        }
    )

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(out_dir),
        "--count",
        "1",
        fetch=fetch,
    )

    assert rc == 0
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert cached["count"] == 1
    assert cached["first"] == "2026-12-19"


# ------------------------------------------------------------------ 失败与保留旧缓存


def test_main_keeps_old_cache_when_fetch_fails(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    api = tmp_path / "manifest.json"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (BAR_A,),
        "2026-12-20T00:00:00Z",
    )
    fetch = FakeFetch(
        {
            ("us", "NVDA"): FetchResult(
                bars=(), source=None, failures=("eastmoney: DataSourceError: em boom",)
            )
        }
    )

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(out_dir),
        "--retries",
        "0",
        "--out",
        str(api),
        fetch=fetch,
    )

    assert rc == 1
    row = json.loads(api.read_text(encoding="utf-8"))["rows"][0]
    assert row["error"] == "eastmoney: DataSourceError: em boom"
    assert row["bars"] == 1
    assert row["source"] == "eastmoney"
    assert row["status"] == "OK"
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert cached["fetched_at"] == "2026-12-20T00:00:00Z"


def test_main_all_failed_without_cache_returns_1(tmp_path: Path) -> None:
    api = tmp_path / "manifest.json"
    fetch = FakeFetch({("us", "NVDA"): DataSourceError("boom")})

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "0",
        "--out",
        str(api),
        fetch=fetch,
    )

    assert rc == 1
    payload = json.loads(api.read_text(encoding="utf-8"))
    assert payload["ok"] == 0
    assert payload["failed"] == 1
    row = payload["rows"][0]
    assert row["error"] == "DataSourceError: boom"
    assert row["status"] == "EMPTY"
    assert row["bars"] == 0
    assert row["source"] is None


def test_main_partial_failure_still_returns_0(tmp_path: Path) -> None:
    api = tmp_path / "manifest.json"
    pool = tmp_path / "pool.json"
    pool.write_text(
        json.dumps(
            {
                "assets": {
                    "us": [
                        {"symbol": "NVDA", "market": 105},
                        {"symbol": "MSFT", "market": 105},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    fetch = FakeFetch({("us", "MSFT"): DataSourceError("boom")})

    rc = _run(
        "--pool",
        str(pool),
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "0",
        "--out",
        str(api),
        fetch=fetch,
    )

    assert rc == 0
    payload = json.loads(api.read_text(encoding="utf-8"))
    assert payload["ok"] == 1
    assert payload["failed"] == 1


# ------------------------------------------------------------------------- 重试


class Flaky:
    """按顺序吐出结果 / 抛错（只剩一项时一直重复它）。"""

    def __init__(self, outcomes: list[FetchResult | Exception]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[PoolEntry] = []

    def __call__(self, entry: PoolEntry, *, count: int, now: datetime) -> FetchResult:
        self.calls.append(entry)
        value = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
        if isinstance(value, Exception):
            raise value
        return value


def test_main_retries_after_exception_then_succeeds(tmp_path: Path) -> None:
    sleeps: list[float] = []
    fetch = Flaky([DataSourceError("boom"), OK_RESULT])

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "2",
        fetch=fetch,
        sleeps=sleeps,
    )

    assert rc == 0
    assert len(fetch.calls) == TWO
    assert sleeps == [0.5]


def test_main_retries_after_empty_result_with_doubling_backoff(tmp_path: Path) -> None:
    sleeps: list[float] = []
    empty = FetchResult(bars=(), source=None, failures=("eastmoney: 空日线",))
    fetch = Flaky([empty, empty, OK_RESULT])

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "2",
        fetch=fetch,
        sleeps=sleeps,
    )

    assert rc == 0
    assert len(fetch.calls) == THREE
    assert sleeps == [0.5, 1.0]


def test_main_retries_exhausted_reports_last_failures(tmp_path: Path) -> None:
    sleeps: list[float] = []
    api = tmp_path / "manifest.json"
    empty = FetchResult(bars=(), source=None, failures=("eastmoney: 空日线",))
    fetch = Flaky([empty, empty])

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "1",
        "--out",
        str(api),
        fetch=fetch,
        sleeps=sleeps,
    )

    assert rc == 1
    assert sleeps == [0.5]
    row = json.loads(api.read_text(encoding="utf-8"))["rows"][0]
    assert row["error"] == "eastmoney: 空日线"


def test_main_failure_without_detail_uses_fallback_message(tmp_path: Path) -> None:
    api = tmp_path / "manifest.json"
    fetch = Flaky([FetchResult(bars=(), source=None, failures=())])

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        "NVDA",
        "--out-dir",
        str(tmp_path / "bars"),
        "--retries",
        "0",
        "--out",
        str(api),
        fetch=fetch,
    )

    assert rc == 1
    assert json.loads(api.read_text(encoding="utf-8"))["rows"][0]["error"] == "取数失败"


# ------------------------------------------------------------- 池文件 / 限流 / 并发


def test_main_pool_file_all_assets_and_throttle(tmp_path: Path) -> None:
    pool = tmp_path / "pool.json"
    pool.write_text(
        json.dumps(
            {
                "assets": {
                    "crypto": [{"symbol": "BTCUSDT"}],
                    "us": [
                        {"symbol": "NVDA", "market": 105},
                        {"symbol": "MSFT", "market": 106},
                    ],
                    "commodity": [{"symbol": "RB"}],
                }
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "bars"
    fetch = FakeFetch(
        {
            ("commodity", "RB"): FetchResult(
                bars=(BAR_A,), source="sina_futures", failures=()
            )
        }
    )
    sleeps: list[float] = []

    rc = _run(
        "--pool",
        str(pool),
        "--out-dir",
        str(out_dir),
        "--workers",
        "1",
        "--min-interval-ms",
        "150",
        fetch=fetch,
        sleeps=sleeps,
        monotonic=0.0,
    )

    assert rc == 0
    assert [(entry.asset, entry.symbol) for entry in fetch.entries] == [
        ("crypto", "BTCUSDT"),
        ("us", "NVDA"),
        ("us", "MSFT"),
        ("commodity", "RB"),
    ]
    assert sleeps == [0.15]
    for asset, symbol in (
        ("crypto", "BTCUSDT"),
        ("us", "NVDA"),
        ("us", "MSFT"),
        ("commodity", "RB"),
    ):
        assert _cache(out_dir, asset, symbol).is_file()


def test_main_workers_parallel_preserves_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool = tmp_path / "pool.json"
    pool.write_text(
        json.dumps(
            {
                "assets": {
                    "commodity": [{"symbol": "RB"}, {"symbol": "M"}, {"symbol": "CU"}]
                }
            }
        ),
        encoding="utf-8",
    )

    rc = _run(
        "--pool",
        str(pool),
        "--out-dir",
        str(tmp_path / "bars"),
        "--workers",
        "3",
        "--json",
    )

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert [row["symbol"] for row in payload["rows"]] == ["RB", "M", "CU"]


def test_main_market_option_and_symbol_normalisation(tmp_path: Path) -> None:
    fetch = FakeFetch()

    rc = _run(
        "--asset",
        "us",
        "--symbols",
        " nvda , , msft ",
        "--market",
        "106",
        "--workers",
        "1",
        "--out-dir",
        str(tmp_path / "bars"),
        fetch=fetch,
    )

    assert rc == 0
    assert fetch.entries == [
        PoolEntry(asset="us", symbol="NVDA", market=106),
        PoolEntry(asset="us", symbol="MSFT", market=106),
    ]


def test_main_non_us_entries_have_no_market(tmp_path: Path) -> None:
    fetch = FakeFetch()

    rc_commodity = _run(
        "--asset",
        "commodity",
        "--symbols",
        "rb",
        "--out-dir",
        str(tmp_path / "bars"),
        fetch=fetch,
    )
    rc_crypto = _run(
        "--asset",
        "crypto",
        "--symbols",
        "btcusdt",
        "--out-dir",
        str(tmp_path / "bars"),
        fetch=fetch,
    )

    assert (rc_commodity, rc_crypto) == (0, 0)
    assert fetch.entries == [
        PoolEntry(asset="commodity", symbol="RB"),
        PoolEntry(asset="crypto", symbol="BTCUSDT"),
    ]


# ------------------------------------------------------------------ dry-run / 坏缓存


def test_main_dry_run_reads_cache_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (BAR_A,),
        "2026-12-21T00:00:00Z",
    )
    pool = tmp_path / "pool.json"
    pool.write_text(
        json.dumps(
            {
                "assets": {
                    "us": [
                        {"symbol": "NVDA", "market": 105},
                        {"symbol": "MSFT", "market": 105},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    fetch = FakeFetch()

    rc = _run(
        "--pool",
        str(pool),
        "--out-dir",
        str(out_dir),
        "--dry-run",
        "--json",
        fetch=fetch,
    )

    assert rc == 0
    assert fetch.entries == []
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert rows[0]["bars"] == 1
    assert rows[0]["source"] == "eastmoney"
    assert rows[0]["error"] is None
    assert rows[1]["bars"] == 0
    assert rows[1]["status"] == "EMPTY"
    assert rows[1]["source"] is None


def test_main_ignores_bad_cache_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    out_dir = tmp_path / "bars"
    path = _cache(out_dir, "us", "NVDA")
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")
    fetch = FakeFetch()

    with caplog.at_level(logging.WARNING, logger="scripts.batch_bars"):
        rc = _run(
            "--asset", "us", "--symbols", "NVDA", "--out-dir", str(out_dir), fetch=fetch
        )

    assert rc == 0
    assert len(fetch.entries) == 1
    assert any("缓存不可用" in record.getMessage() for record in caplog.records)
    cached = json.loads(path.read_text(encoding="utf-8"))
    assert cached["count"] == 1


def test_main_ignores_cache_of_other_symbol(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="MSFT", market=105),
        (BAR_A,),
        "2026-12-21T00:00:00Z",
    )
    fetch = FakeFetch()

    rc = _run(
        "--asset", "us", "--symbols", "NVDA", "--out-dir", str(out_dir), fetch=fetch
    )

    assert rc == 0
    assert len(fetch.entries) == 1


def test_main_empty_fresh_cache_is_refetched(tmp_path: Path) -> None:
    out_dir = tmp_path / "bars"
    _seed(
        _cache(out_dir, "us", "NVDA"),
        PoolEntry(asset="us", symbol="NVDA", market=105),
        (),
        "2026-12-21T00:00:00Z",
    )
    fetch = FakeFetch()

    rc = _run(
        "--asset", "us", "--symbols", "NVDA", "--out-dir", str(out_dir), fetch=fetch
    )

    assert rc == 0
    assert len(fetch.entries) == 1
    cached = json.loads(_cache(out_dir, "us", "NVDA").read_text(encoding="utf-8"))
    assert cached["count"] == 1


def test_read_cache_returns_none_when_missing(tmp_path: Path) -> None:
    entry = PoolEntry(asset="us", symbol="NVDA", market=105)

    assert script._read_cache(tmp_path / "absent.json", entry) is None


def test_read_cache_returns_none_when_path_is_directory(tmp_path: Path) -> None:
    entry = PoolEntry(asset="us", symbol="NVDA", market=105)
    path = tmp_path / "dir.json"
    path.mkdir()

    assert script._read_cache(path, entry) is None


# ------------------------------------------------------------------ 参数 / 输入错误


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (("--count", "0"), "--count 必须 ≥ 1"),
        (("--workers", "0"), "--workers 必须 ≥ 1"),
        (("--retries", "-1"), "--retries 不能为负"),
        (("--min-interval-ms", "-5"), "--min-interval-ms 不能为负"),
        (("--symbols", "NVDA"), "--symbols 需要同时给 --asset"),
    ],
)
def test_main_rejects_bad_args(
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
    message: str,
) -> None:
    rc = _run(*extra)

    assert rc == script.EXIT_INPUT_ERROR
    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""


def test_main_asset_without_symbols_is_input_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = _run("--asset", "us")

    assert rc == script.EXIT_INPUT_ERROR
    assert "batch_bars.symbols" in capsys.readouterr().err


def test_main_blank_symbols_is_input_error(capsys: pytest.CaptureFixture[str]) -> None:
    rc = _run("--asset", "us", "--symbols", " , ")

    assert rc == script.EXIT_INPUT_ERROR
    assert "batch_bars.symbols" in capsys.readouterr().err


def test_main_missing_pool_file_is_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run("--pool", str(tmp_path / "nope.json"))

    assert rc == script.EXIT_INPUT_ERROR
    assert "品种池文件不存在" in capsys.readouterr().err


def test_main_bad_pool_json_is_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool = tmp_path / "pool.json"
    pool.write_text("{", encoding="utf-8")

    rc = _run("--pool", str(pool))

    assert rc == script.EXIT_INPUT_ERROR
    assert capsys.readouterr().err != ""


# ----------------------------------------------------------------------- Throttle


def test_throttle_does_not_sleep_when_interval_elapsed() -> None:
    sleeps: list[float] = []
    values = iter([0.0, 0.0, 0.1, 0.3])
    throttle = script.Throttle(100, clock=lambda: next(values), sleep=sleeps.append)

    throttle.wait()
    throttle.wait()

    assert sleeps == []


def test_throttle_sleeps_remaining_interval() -> None:
    sleeps: list[float] = []
    throttle = script.Throttle(100, clock=lambda: 0.0, sleep=sleeps.append)

    throttle.wait()
    throttle.wait()

    assert sleeps == [0.1]


def test_throttle_zero_interval_never_sleeps() -> None:
    sleeps: list[float] = []
    throttle = script.Throttle(0, clock=lambda: 0.0, sleep=sleeps.append)

    throttle.wait()
    throttle.wait()

    assert sleeps == []
