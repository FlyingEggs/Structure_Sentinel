"""批量日线行情层（卡 9-28）：按品种池并发抓日线 → 本地缓存 → 缺口/过期汇总 → manifest。

用法::

    uv run python scripts/batch_bars.py --asset us --symbols NVDA --out-dir data/bars
    uv run python scripts/batch_bars.py --asset commodity --symbols RB --out-dir data/bars
    uv run python scripts/batch_bars.py --asset crypto --symbols BTCUSDT --out-dir data/bars
    uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --workers 4 \
        --out data/reports/bars-manifest.json --json
    uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --dry-run

口径（卡 9-28 D1..D7，详见 docs/task-cards/card-9-28-batch-bars-cache.md）：

- 缓存 `<out-dir>/<asset>/<SYMBOL>.json`（原子写）；`fetched_at` 已到今天（UTC）且非空 → 默认跳过网络
  （`--force` 强制重抓）；
- 合并：同 date 以新为准、升序；**抓取失败保留旧缓存**并给该行 `error`（单品种失败不阻断）；
- 缺口：期望日历是近似（crypto 每天；us/commodity 周一至周五，**不含节假日表**）；
- 退出码：``0`` 至少一个成功 / ``1`` 全部失败 / ``2`` 参数或品种池非法。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.bars_pool import (
    ASSETS,
    BarPoint,
    CachedBars,
    PoolEntry,
    cache_relpath,
    detect_gaps,
    dump_bars,
    merge_bars,
    parse_bars,
    parse_pool,
)
from structure_sentinel.services.bars_provider import FetchResult, fetch_daily

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POOL = ROOT / "data" / "pools" / "watchlist.json"
DEFAULT_OUT_DIR = ROOT / "data" / "bars"
EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DAY_LENGTH = 10
DEFAULT_COUNT = 400
DEFAULT_WORKERS = 4
DEFAULT_RETRIES = 1
DEFAULT_MARKET = 105
RETRY_BASE_S = 0.5
DASH = "-"
TABLE_HEADER = "asset symbol status bars first last gaps stale source error"
DEFAULT_MIN_INTERVAL_MS: dict[str, int] = {"crypto": 0, "us": 150, "commodity": 150}

Fetcher = Callable[..., FetchResult]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class RowResult:
    """一个品种的汇总行（manifest 一行）。"""

    entry: PoolEntry
    bars: int
    first: str | None
    last: str | None
    missing_count: int
    missing_dates: tuple[str, ...]
    missing_more: int
    stale_days: int
    status: str
    source: str | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Context:
    """一轮批量的不可变配置（传给每个 worker）。"""

    out_dir: Path
    count: int
    now: datetime
    force: bool
    dry_run: bool
    retries: int
    fetch: Fetcher
    sleep: Callable[[float], None]


class Throttle:
    """按资产类的最小请求间隔（互斥锁 + 可注入单调钟 / 睡眠，便于单测）。"""

    def __init__(
        self,
        interval_ms: int,
        *,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        self._interval_s = interval_ms / 1000.0
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last: float | None = None

    def wait(self) -> None:
        if self._interval_s <= 0.0:
            return
        with self._lock:
            now = self._clock()
            if self._last is not None:
                delay = self._interval_s - (now - self._last)
                if delay > 0.0:
                    self._sleep(delay)
            self._last = self._clock()


def _read_cache(path: Path, entry: PoolEntry) -> CachedBars | None:
    """读缓存：文件不存在 → ``None``；坏缓存 → warning + ``None``（降级为无缓存，不崩）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        return parse_bars(text, asset=entry.asset, symbol=entry.symbol)
    except SnapshotValidationError as exc:
        LOGGER.warning("缓存不可用（%s）：%s", path, exc)
        return None


def _write_atomic(path: Path, text: str) -> None:
    """原子写：先写 ``.tmp`` 再 ``replace``（同 monitor 的 state 写法）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _write_cache(
    path: Path,
    entry: PoolEntry,
    bars: Sequence[BarPoint],
    *,
    source: str,
    fetched_at: str,
) -> None:
    _write_atomic(path, dump_bars(entry, bars, source=source, fetched_at=fetched_at))


def _fetch_with_retries(entry: PoolEntry, ctx: Context) -> FetchResult:
    """按 ``--retries`` 重试整条链（仅在没有 bars 或抛错时）；退避 ``0.5s × 2^n``。"""
    last = FetchResult(bars=(), source=None, failures=("未尝试",))
    for attempt in range(ctx.retries + 1):
        try:
            result = ctx.fetch(entry, count=ctx.count, now=ctx.now)
        except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
            last = FetchResult(
                bars=(), source=None, failures=(f"{type(exc).__name__}: {exc}",)
            )
        else:
            if result.bars:
                return result
            last = result
        if attempt < ctx.retries:
            ctx.sleep(RETRY_BASE_S * (2**attempt))
    return last


def _process(entry: PoolEntry, ctx: Context, throttle: Throttle) -> RowResult:
    """一个品种：读缓存 →（必要时）抓取并合并落盘 → 缺口/过期。"""
    path = ctx.out_dir / cache_relpath(entry)
    cached = _read_cache(path, entry)
    as_of = ctx.now.astimezone(timezone.utc).date().isoformat()
    stamp = ctx.now.strftime(STAMP_FORMAT)
    source: str | None = cached.source if cached is not None else None
    bars: tuple[BarPoint, ...] = cached.bars if cached is not None else ()
    error: str | None = None
    fresh = (
        cached is not None
        and not ctx.force
        and cached.fetched_at[:DAY_LENGTH] == as_of
        and bool(cached.bars)
    )
    if not ctx.dry_run and not fresh:
        throttle.wait()
        result = _fetch_with_retries(entry, ctx)
        if result.bars:
            bars = merge_bars(bars, result.bars)[-ctx.count :]
            source = result.source if result.source is not None else DASH
            _write_cache(path, entry, bars, source=source, fetched_at=stamp)
        else:
            error = "; ".join(result.failures) if result.failures else "取数失败"
    gaps = detect_gaps(bars, asset=entry.asset, as_of=as_of)
    return RowResult(
        entry=entry,
        bars=len(bars),
        first=bars[0].date if bars else None,
        last=bars[-1].date if bars else None,
        missing_count=gaps.missing_count,
        missing_dates=gaps.missing_dates,
        missing_more=gaps.missing_more,
        stale_days=gaps.stale_days,
        status=gaps.status,
        source=source,
        error=error,
    )


def _run_all(
    entries: Sequence[PoolEntry],
    ctx: Context,
    throttles: dict[str, Throttle],
    *,
    workers: int,
) -> tuple[RowResult, ...]:
    """并发跑完（``workers <= 1`` 串行）；结果顺序与池顺序一致。"""
    if workers <= 1:
        return tuple(_process(entry, ctx, throttles[entry.asset]) for entry in entries)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_process, entry, ctx, throttles[entry.asset])
            for entry in entries
        ]
        return tuple(future.result() for future in futures)


def _manifest(
    results: Sequence[RowResult], *, generated_at: str, as_of: str
) -> dict[str, object]:
    rows = [
        {
            "asset": item.entry.asset,
            "symbol": item.entry.symbol,
            "status": item.status,
            "bars": item.bars,
            "first": item.first,
            "last": item.last,
            "missing_count": item.missing_count,
            "missing_dates": list(item.missing_dates),
            "missing_more": item.missing_more,
            "stale_days": item.stale_days,
            "source": item.source,
            "error": item.error,
        }
        for item in results
    ]
    failed = sum(1 for item in results if item.error is not None)
    return {
        "generated_at": generated_at,
        "as_of": as_of,
        "pool_size": len(results),
        "ok": len(results) - failed,
        "failed": failed,
        "rows": rows,
    }


def _row_text(item: RowResult) -> str:
    return " ".join(
        [
            item.entry.asset,
            item.entry.symbol,
            item.status,
            str(item.bars),
            item.first or DASH,
            item.last or DASH,
            str(item.missing_count),
            str(item.stale_days),
            item.source or DASH,
            item.error or DASH,
        ]
    )


def _table(results: Sequence[RowResult]) -> list[str]:
    return [TABLE_HEADER, *(_row_text(item) for item in results)]


def _entries(args: argparse.Namespace) -> tuple[PoolEntry, ...]:
    """品种池：``--asset + --symbols`` 临时小池，或 ``--pool`` 文件（默认 data/pools/watchlist.json）。"""
    if args.asset is not None:
        symbols = (
            tuple(part.strip() for part in args.symbols.split(",") if part.strip())
            if args.symbols is not None
            else ()
        )
        if not symbols:
            raise SnapshotValidationError(
                "batch_bars.symbols", "--asset 需要配合非空 --symbols"
            )
        rows = [
            {"symbol": symbol}
            if args.asset != "us"
            else {"symbol": symbol, "market": args.market}
            for symbol in symbols
        ]
        return parse_pool({"assets": {args.asset: rows}})
    path = args.pool if args.pool is not None else DEFAULT_POOL
    if not path.is_file():
        raise SnapshotValidationError("batch_bars.pool", f"品种池文件不存在：{path}")
    return parse_pool(json.loads(path.read_text(encoding="utf-8")))


def _interval(args: argparse.Namespace, asset: str) -> int:
    if args.min_interval_ms is not None:
        return int(args.min_interval_ms)
    return DEFAULT_MIN_INTERVAL_MS[asset]


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="批量日线行情层（并发抓取 + 本地缓存 + 缺口检测；卡 9-28）"
    )
    parser.add_argument(
        "--pool", type=Path, default=None, help=f"品种池 JSON（默认 {DEFAULT_POOL}）"
    )
    parser.add_argument(
        "--asset", choices=list(ASSETS), help="临时小池的资产类（配合 --symbols）"
    )
    parser.add_argument(
        "--symbols",
        help="逗号分隔标的（配合 --asset；us 默认 market=105，可用 --market 改）",
    )
    parser.add_argument(
        "--market",
        type=int,
        default=DEFAULT_MARKET,
        help="us 的市场码（105/106/107，默认 105）",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, dest="out_dir")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument(
        "--min-interval-ms", type=int, default=None, dest="min_interval_ms"
    )
    parser.add_argument("--retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument("--force", action="store_true", help="忽略今日缓存，强制重抓")
    parser.add_argument(
        "--dry-run", action="store_true", dest="dry_run", help="不联网，只读缓存 + 缺口"
    )
    parser.add_argument("--json", action="store_true", help="stdout 输出 manifest JSON")
    parser.add_argument("--out", type=Path, default=None, help="manifest JSON 落盘路径")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.count < 1:
        return "--count 必须 ≥ 1"
    if args.workers < 1:
        return "--workers 必须 ≥ 1"
    if args.retries < 0:
        return "--retries 不能为负"
    if args.min_interval_ms is not None and args.min_interval_ms < 0:
        return "--min-interval-ms 不能为负"
    if args.symbols is not None and args.asset is None:
        return "--symbols 需要同时给 --asset"
    return None


def main(
    argv: Sequence[str] | None = None,
    *,
    fetch: Fetcher = fetch_daily,
    clock: Callable[[], datetime] = _utc_now,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> int:
    """跑一遍批量日线；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        entries = _entries(args)
    except (SnapshotValidationError, OSError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    now = clock()
    as_of = now.astimezone(timezone.utc).date().isoformat()
    stamp = now.strftime(STAMP_FORMAT)
    ctx = Context(
        out_dir=args.out_dir,
        count=args.count,
        now=now,
        force=args.force,
        dry_run=args.dry_run,
        retries=args.retries,
        fetch=fetch,
        sleep=sleep,
    )
    throttles = {
        asset: Throttle(_interval(args, asset), clock=monotonic, sleep=sleep)
        for asset in ASSETS
    }
    results = _run_all(entries, ctx, throttles, workers=args.workers)
    payload = _manifest(results, generated_at=stamp, as_of=as_of)
    if args.out is not None:
        _write_atomic(
            args.out,
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
    if args.json:
        sys.stdout.write(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )
    else:
        for line in _table(results):
            sys.stdout.write(line + "\n")
    ok = sum(1 for item in results if item.error is None)
    return EXIT_OK if ok >= 1 else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
