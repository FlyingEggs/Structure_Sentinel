"""下载历史 K 线：Binance 公共 klines → ``data/history/*.csv``（卡 7-5）。

用法：
    uv run python scripts/fetch_history.py --symbol BTCUSDT --interval 1h \\
        --start 2022-12-01 --end 2026-12-16 --out data/history/btc_1h.csv

stdout 输出一行指纹：``rows=… first=… last=… span_days=… sha256=…``——
报表记它，CSV 本身不入库（卡 7-5 D1）。
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import history
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import HttpxJsonTransport

EXIT_OK = 0
EXIT_INPUT_ERROR = 2


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="下载历史 K 线（Binance 公共端点）")
    parser.add_argument("--symbol", required=True, help="交易对，如 BTCUSDT")
    parser.add_argument("--interval", default="1h", help="K 线周期（默认 1h）")
    parser.add_argument("--start", required=True, help="起始时间（ISO8601，含日期）")
    parser.add_argument("--end", help="结束时间（ISO8601；缺省=现在 UTC）")
    parser.add_argument("--out", required=True, type=Path, help="输出 CSV 路径")
    parser.add_argument(
        "--limit", type=int, default=history.PAGE_LIMIT, help="每页根数"
    )
    parser.add_argument(
        "--max-pages", type=int, default=history.MAX_PAGES, help="分页上限（防死循环）"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        end_text = args.end or datetime.now(timezone.utc).isoformat()
        request = history.FetchRequest(
            symbol=args.symbol,
            interval=args.interval,
            start_ms=history.parse_timestamp(args.start),
            end_ms=history.parse_timestamp(end_text),
            limit=args.limit,
            max_pages=args.max_pages,
        )
        rows = history.fetch_range(HttpxJsonTransport(), request)
        summary = history.write_csv(args.out, rows)
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    sys.stdout.write(
        f"rows={summary.rows} first={summary.first} last={summary.last} "
        f"span_days={summary.span_days:.2f} sha256={summary.sha256}\n"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
