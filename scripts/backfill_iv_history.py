"""回填 IV 滚动历史：DoltHub 历史期权链 → ``data/history/iv/<SYMBOL>.jsonl``（卡 8-15b，冷启动用）。

用法：
    uv run python scripts/backfill_iv_history.py --symbol NVDA --days 30

口径与偏差（详见 docs/task-cards/card-8-15b-iv-history-backfill.md）：
- 逐日窄查询 DoltHub（**区间查询会 `context deadline exceeded`**）；只补缺失日（已有 live 值不覆盖）；
- 取「到期 20–45 天、|delta−0.5| 最小」的 call 的 ``vol × 100``（百分点），标注 ``src=dolthub_atm30_approx``；
- 与 CBOE ``iv30`` 有系统偏差（实测同日 NVDA 56.1 vs 50.5）——**只用于冷启动**，不写校正系数。
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from structure_sentinel.services.iv_backfill import (
    existing_days,
    record_samples,
    samples_from_rows,
)
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.dolthub import (
    DoltHubOptionsClient,
    OptionRow,
    atm30_query,
)
from structure_sentinel.services.sources.http import HttpxTransport

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
IV_HISTORY_DIR_ENV = "IV_HISTORY_DIR"
DEFAULT_OUT_DIR = "data/history/iv"
WEEKEND_START = 5


@dataclass(frozen=True, slots=True)
class _Outcome:
    """单个 symbol 的一次回填结果（一行摘要）。"""

    symbol: str
    days: int
    picked: int
    skipped: int
    added: int
    dup: int
    first: str
    last: str

    def line(self) -> str:
        """stdout 摘要行（测试钉死格式）。"""
        return (
            f"symbol={self.symbol} days={self.days} picked={self.picked} "
            f"skipped={self.skipped} added={self.added} dup={self.dup} "
            f"first={self.first} last={self.last}"
        )


@dataclass(frozen=True, slots=True)
class _Settings:
    """一次运行的输出/节流开关（打包传参，避免超参数个数）。"""

    out_dir: Path
    sleep_s: float
    dry_run: bool


def _transport() -> HttpxTransport:
    """默认传输（测试在此打桩，避免真网络）。"""
    return HttpxTransport(timeout_s=120.0)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="回填 IV 滚动历史（DoltHub 历史期权链，冷启动）"
    )
    parser.add_argument(
        "--symbol",
        action="append",
        required=True,
        help="代码（可多次 / 逗号分隔），如 NVDA",
    )
    parser.add_argument(
        "--days", type=int, default=30, help="从 --end 往前回看的自然日数（默认 30）"
    )
    parser.add_argument("--end", help="窗口结束日 YYYY-MM-DD（默认今天 UTC）")
    parser.add_argument(
        "--out-dir",
        type=Path,
        help="历史目录（缺省 $IV_HISTORY_DIR 或 data/history/iv）",
    )
    parser.add_argument(
        "--sleep", type=float, default=0.3, help="每次查询后的节流秒数（默认 0.3）"
    )
    parser.add_argument("--base-url", help="覆盖 DoltHub 端点（测试 / 镜像用）")
    parser.add_argument("--dry-run", action="store_true", help="只查不写盘")
    return parser.parse_args(argv)


def _symbols(raw_values: Sequence[str]) -> tuple[str, ...]:
    symbols: list[str] = []
    for raw in raw_values:
        symbols.extend(part.strip().upper() for part in raw.split(",") if part.strip())
    return tuple(symbols)


def _end_error(text: str | None) -> str | None:
    if text is None:
        return None
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        return f"--end 不是合法日期：{exc}"
    return None


def _end_of(args: argparse.Namespace) -> date:
    return (
        date.fromisoformat(args.end) if args.end else datetime.now(timezone.utc).date()
    )


def _symbol_error(symbol: str, end: date) -> str | None:
    try:
        atm30_query(symbol, end)
    except ValueError as exc:
        return str(exc)
    return None


def _validate(args: argparse.Namespace) -> str | None:
    """参数校验：返回首条错误消息，或 None（通过）。"""
    end_error = _end_error(args.end)
    if end_error is not None:
        return end_error
    if args.days < 1:
        return "--days 必须 >= 1"
    end = _end_of(args)
    for symbol in _symbols(args.symbol):
        message = _symbol_error(symbol, end)
        if message is not None:
            return message
    return None


def _weekdays(end: date, days: int) -> tuple[date, ...]:
    """窗口内的工作日（从 end 往前数 ``days`` 个自然日，跳过周末）。"""
    return tuple(
        day
        for offset in range(days)
        if (day := end - timedelta(days=offset)).weekday() < WEEKEND_START
    )


def _client(args: argparse.Namespace) -> DoltHubOptionsClient:
    transport = _transport()
    if args.base_url:
        return DoltHubOptionsClient(transport, base_url=args.base_url)
    return DoltHubOptionsClient(transport)


def _rows_or_none(
    client: DoltHubOptionsClient, symbol: str, day: date
) -> tuple[OptionRow, ...] | None:
    """取一日行；取不到（DataSourceError）→ None（跳过该日，不中断）。"""
    try:
        return client.fetch_calls(symbol, day)
    except DataSourceError:
        return None


def _collect(
    client: DoltHubOptionsClient,
    symbol: str,
    days_list: Sequence[date],
    sleep_s: float,
) -> tuple[dict[str, float], int]:
    """逐日采样；返回（样本, 跳过日数）。"""
    samples: dict[str, float] = {}
    skipped = 0
    last_index = len(days_list) - 1
    for index, day in enumerate(days_list):
        rows = _rows_or_none(client, symbol, day)
        found = {} if rows is None else samples_from_rows(rows, day)
        if found:
            samples.update(found)
        else:
            skipped += 1
        if sleep_s > 0 and index < last_index:
            time.sleep(sleep_s)
    return samples, skipped


def _persist(
    path: Path, samples: dict[str, float], *, dry_run: bool
) -> tuple[int, int]:
    """写盘（或 dry-run 只算计数）；返回（新增, 已存在跳过）。"""
    if not dry_run:
        return record_samples(path, samples)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    existing = existing_days(text)
    added = sum(1 for day in samples if day not in existing)
    return added, len(samples) - added


def _process_symbol(
    client: DoltHubOptionsClient,
    symbol: str,
    days_list: Sequence[date],
    settings: _Settings,
) -> _Outcome:
    samples, skipped = _collect(client, symbol, days_list, settings.sleep_s)
    path = settings.out_dir / f"{symbol}.jsonl"
    added, dup = _persist(path, samples, dry_run=settings.dry_run)
    return _Outcome(
        symbol=symbol,
        days=len(days_list),
        picked=len(samples),
        skipped=skipped,
        added=added,
        dup=dup,
        first=min(samples, default="-"),
        last=max(samples, default="-"),
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    error = _validate(args)
    if error is not None:
        sys.stderr.write(f"{error}\n")
        return EXIT_INPUT_ERROR
    out_dir = args.out_dir or Path(os.environ.get(IV_HISTORY_DIR_ENV, DEFAULT_OUT_DIR))
    settings = _Settings(out_dir=out_dir, sleep_s=args.sleep, dry_run=args.dry_run)
    days_list = _weekdays(_end_of(args), args.days)
    client = _client(args)
    outcomes = [
        _process_symbol(client, symbol, days_list, settings)
        for symbol in _symbols(args.symbol)
    ]
    for outcome in outcomes:
        sys.stdout.write(outcome.line() + "\n")
    return EXIT_OK if any(outcome.picked for outcome in outcomes) else EXIT_INPUT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
