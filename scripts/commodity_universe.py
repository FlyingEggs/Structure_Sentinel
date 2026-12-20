"""商品期货品种池筛选（卡 9-19）：新浪日线 → 近 N 日均 OI/量 → 门槛 → Top-N。

用法::

    uv run python scripts/commodity_universe.py
    uv run python scripts/commodity_universe.py --top 12 --min-oi 200000
    uv run python scripts/commodity_universe.py --sort volume --json
    uv run python scripts/commodity_universe.py --out data/instruments/commodities_universe.json

口径见 `services/commodity_universe.py`。单品种失败不阻断（ERROR 行）；退出码 ``0`` 产出 / ``1`` 全部失败 / ``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.commodity_universe import (
    CANDIDATE_CODES,
    DEFAULT_MIN_OI,
    DEFAULT_MIN_VOLUME,
    DEFAULT_TOP,
    DEFAULT_WINDOW,
    SORT_KEYS,
    STATUS_ERROR,
    DailyPoint,
    UniverseReport,
    UniverseRow,
    rank,
    render_json,
    render_markdown,
    summarize,
)
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient

LOGGER = logging.getLogger(__name__)
EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DEFAULT_SLEEP_S = 0.3
TIMEOUT_S = 30.0

Fetcher = Callable[[str, int], tuple[DailyPoint, ...]]


def _fetch(code: str, window: int) -> tuple[DailyPoint, ...]:
    """默认取数：新浪期货日线（根代码 → 连续合约，如 RB → RB0）。"""
    rows = SinaFuturesClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        code, window
    )
    return tuple(
        DailyPoint(
            date=row.date,
            close=row.close,
            volume=row.volume,
            open_interest=row.open_interest,
        )
        for row in rows
    )


def _row(code: str, *, fetch: Fetcher, window: int) -> UniverseRow:
    try:
        return summarize(code, fetch(code, window), window)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("取数失败（%s）：%s", code, exc)
        return UniverseRow(
            code=code, status=STATUS_ERROR, error=f"{type(exc).__name__}: {exc}"
        )


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="商品期货品种池筛选（近 N 日均持仓量/成交量 Top-N）"
    )
    parser.add_argument("--top", type=int, default=DEFAULT_TOP)
    parser.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    parser.add_argument("--min-oi", type=float, default=DEFAULT_MIN_OI, dest="min_oi")
    parser.add_argument(
        "--min-volume", type=float, default=DEFAULT_MIN_VOLUME, dest="min_volume"
    )
    parser.add_argument(
        "--sort", choices=SORT_KEYS, default=SORT_KEYS[0], dest="sort_by"
    )
    parser.add_argument("--sleep", type=float, default=DEFAULT_SLEEP_S)
    parser.add_argument("--out", type=Path, help="JSON 落盘路径")
    parser.add_argument("--json", action="store_true", help="stdout 输出 JSON")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.window < 1:
        return "--window 必须 ≥ 1"
    if args.top < 1:
        return "--top 必须 ≥ 1"
    if args.min_oi < 0.0:
        return "--min-oi 不能为负"
    if args.min_volume < 0.0:
        return "--min-volume 不能为负"
    if args.sleep < 0.0:
        return "--sleep 不能为负"
    return None


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    fetch: Fetcher = _fetch,
    clock: Callable[[], datetime] = utc_now,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """跑一遍候选表 → 输出品种池；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    rows: list[UniverseRow] = []
    for index, code in enumerate(CANDIDATE_CODES):
        if index and args.sleep > 0.0:
            sleep(args.sleep)
        rows.append(_row(code, fetch=fetch, window=args.window))
    report = UniverseReport(
        generated_at=clock().strftime(STAMP_FORMAT),
        window=args.window,
        min_oi=args.min_oi,
        min_volume=args.min_volume,
        sort_by=args.sort_by,
        rows=rank(
            rows,
            top=args.top,
            sort_by=args.sort_by,
            min_oi=args.min_oi,
            min_volume=args.min_volume,
        ),
    )
    if args.json:
        sys.stdout.write(render_json(report) + "\n")
    elif args.out is None:
        sys.stdout.write(render_markdown(report) + "\n")
    if args.out is not None:
        _write(args.out, render_json(report))
    return EXIT_OK if any(row.error is None for row in rows) else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
