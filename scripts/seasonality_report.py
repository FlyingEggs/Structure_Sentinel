"""商品季节性统计（卡 9-20）：新浪日线 → 月收益 → 月份效应（仅参考，不接引擎）。

用法::

    uv run python scripts/seasonality_report.py
    uv run python scripts/seasonality_report.py --symbols RB,M --bars 4000
    uv run python scripts/seasonality_report.py --json

口径见 `services/seasonality.py`。单品种失败不阻断（error 行）；退出码 ``0`` 产出 / ``1`` 全部失败 / ``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.commodity_universe import DailyPoint
from structure_sentinel.services.seasonality import (
    SeasonalityReport,
    SymbolSeasonality,
    monthly_effects,
    monthly_returns,
    render_json,
    render_markdown,
)
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.sina_futures import (
    SinaFuturesClient,
    sina_futures_symbol,
)

LOGGER = logging.getLogger(__name__)
EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DEFAULT_SYMBOLS = "RB,M"
DEFAULT_BARS = 4000
TIMEOUT_S = 30.0
MIN_BARS = 2

Fetcher = Callable[[str, int], tuple[DailyPoint, ...]]


def _fetch(symbol: str, bars: int) -> tuple[DailyPoint, ...]:
    """默认取数：新浪期货日线（入参是根代码，如 ``RB``；返回该合约全历史末尾 bars 根）。"""
    rows = SinaFuturesClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        symbol, bars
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


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="商品季节性统计（月份效应：月均收益 / 胜率 / 样本数）"
    )
    parser.add_argument(
        "--symbols", default=DEFAULT_SYMBOLS, help="逗号分隔的连续合约根代码（RB,M）"
    )
    parser.add_argument("--bars", type=int, default=DEFAULT_BARS)
    parser.add_argument("--out", type=Path, help="JSON 落盘路径")
    parser.add_argument("--json", action="store_true", help="stdout 输出 JSON")
    return parser.parse_args(argv)


def _symbols(raw: str) -> tuple[str, ...]:
    return tuple(part.strip().upper() for part in raw.split(",") if part.strip())


def _one(code: str, *, fetch: Fetcher, bars: int) -> SymbolSeasonality:
    label = sina_futures_symbol(code)
    try:
        points = fetch(code, bars)
        months = monthly_effects(monthly_returns(points))
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("季节性计算失败（%s）：%s", code, exc)
        return SymbolSeasonality(
            symbol=label, bars=0, error=f"{type(exc).__name__}: {exc}"
        )
    return SymbolSeasonality(symbol=label, bars=len(points), months=months)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    fetch: Fetcher = _fetch,
    clock: Callable[[], datetime] = utc_now,
) -> int:
    """跑 月份效应 并输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.bars < MIN_BARS:
        sys.stderr.write(f"--bars 必须 ≥ {MIN_BARS}\n")
        return EXIT_INPUT_ERROR
    codes = _symbols(args.symbols)
    if not codes:
        sys.stderr.write("--symbols 不能为空\n")
        return EXIT_INPUT_ERROR
    results = tuple(_one(code, fetch=fetch, bars=args.bars) for code in codes)
    report = SeasonalityReport(
        generated_at=clock().strftime(STAMP_FORMAT), symbols=results
    )
    if args.json:
        sys.stdout.write(render_json(report) + "\n")
    elif args.out is None:
        sys.stdout.write(render_markdown(report) + "\n")
    if args.out is not None:
        _write(args.out, render_json(report))
    ok = any(item.error is None for item in results)
    return EXIT_OK if ok else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
