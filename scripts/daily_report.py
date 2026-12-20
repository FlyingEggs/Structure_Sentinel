"""每日分析与策略日报（卡 9-14）：一条命令产出 Markdown / JSON。

用法::

    uv run python scripts/daily_report.py
    uv run python scripts/daily_report.py --out docs/reports/daily-2026-12-20.md
    uv run python scripts/daily_report.py --json --crypto-top 5 --us-top 10

三段（缺一段不阻断，失败写进报告并 ``logging.warning``）：

1. 加密结构快照：**子进程**调 `scripts/scan_spot_market.py --json`（8-3 口径）；
2. 美股结构快照：**子进程**调 `scripts/scan_us_market.py --verify off --json`（8-5 口径）；
3. 日线波段 setup：卡 9-15 的 ``swing_metrics`` / ``evaluate_swing_setups``，取数用
   Binance 日线（8-1）/ 新浪美股日线（8-15）/ 新浪期货日线（9-13），未收盘的最后一根丢弃。

退出码（卡 9-14 D5）：``0`` 报告已产出（允许含 ERROR 行 / 失败段）；``1`` 三段全失败；
``2`` 参数非法（argparse 默认 / 数值下界）。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.daily_report import (
    DISCLAIMER_LINES,
    DailyReport,
    DecisionSection,
    ReportMeta,
    SwingRow,
    failure_swing_row,
    parse_scan_rows,
    render_json,
    render_markdown,
    summarize_decisions,
    swing_row,
)
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.sources.sina_us import SinaUsClient

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2

DEFAULT_CRYPTO_TOP = 10
DEFAULT_US_TOP = 20
DEFAULT_SWING_BARS = 400
DEFAULT_SLEEP_S = 0.4
TIMEOUT_S = 30.0
SCAN_TIMEOUT_S = 600.0
# 子进程 stdout 是管道：Windows 默认按本地代码页（GBK）写 → 强制 UTF-8，否则中文报错文案会乱码
CHILD_ENV = {"PYTHONIOENCODING": "utf-8"}
MS_PER_DAY = 86_400_000
BUFFER_BARS = 5

SPOT_SCAN = ROOT / "scripts" / "scan_spot_market.py"
US_SCAN = ROOT / "scripts" / "scan_us_market.py"
CRYPTO_TITLE = "加密 Top-{top}（CoinLore 市值 → Binance 现货）"
US_TITLE = "美股 Top-{top}（东财市值榜 → 日线）"

# 波段 universe（卡 9-14 D4）：加密 10 = btc/eth + 8 个现货代币，与注册表逐字一致（测试锁死）
CRYPTO_PAIRS: tuple[str, ...] = (
    "BTCUSDT",
    "ETHUSDT",
    "PAXGUSDT",
    "XAUTUSDT",
    "NVDABUSDT",
    "TSLABUSDT",
    "AAPLBUSDT",
    "MSFTBUSDT",
    "MSTRBUSDT",
    "COINBUSDT",
)
US_SYMBOLS: tuple[str, ...] = (
    "AAPL",
    "GOOGL",
    "GOOG",
    "NVDA",
    "MSFT",
    "AMZN",
    "AVGO",
    "TSM",
    "META",
    "TSLA",
)
FUTURES_SYMBOLS: tuple[str, ...] = ("RB", "M")

GROUP_CRYPTO = "CRYPTO"
GROUP_US = "US_STOCK"
GROUP_FUTURES = "FUTURES"


@dataclass(frozen=True, slots=True)
class ScanOutcome:
    """一次扫描子进程的结果（只留退出码与 stdout）。"""

    exit_code: int
    stdout: str


ScanRunner = Callable[[Sequence[str]], ScanOutcome]
SwingFetcher = Callable[[str, int], tuple[PriceBar, ...]]


@dataclass(frozen=True, slots=True)
class SwingUniverse:
    """一段波段取数：组名 + 标的清单 + 取数函数。"""

    group: str
    symbols: tuple[str, ...]
    fetch: SwingFetcher


def run_scan(args: Sequence[str], *, timeout: float = SCAN_TIMEOUT_S) -> ScanOutcome:
    """默认 runner：``sys.executable`` + 参数跑扫描脚本（cwd = 仓库根，带超时）。"""
    completed = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        env={**os.environ, **CHILD_ENV},
    )
    return ScanOutcome(exit_code=completed.returncode, stdout=completed.stdout)


def crypto_daily(symbol: str, bars: int) -> tuple[PriceBar, ...]:
    """Binance 现货日线（8-1 口径）：未收盘的最后一根丢弃（同 8-3 D2）。"""
    now_ms = int(utc_now().timestamp() * 1000)
    request = FetchRequest(
        symbol=symbol,
        interval="1d",
        start_ms=now_ms - (bars + BUFFER_BARS) * MS_PER_DAY,
        end_ms=now_ms,
        limit=PAGE_LIMIT,
        max_pages=2,
    )
    rows = fetch_range(HttpxJsonTransport(), request)
    closed = [row for row in rows if row.open_time_ms + MS_PER_DAY <= now_ms]
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in closed[-bars:]
    )


def us_daily(symbol: str, bars: int) -> tuple[PriceBar, ...]:
    """新浪美股日线（8-15 的第三源口径，返回全历史末 N 根）。"""
    rows = SinaUsClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        symbol, bars
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def futures_daily(symbol: str, bars: int) -> tuple[PriceBar, ...]:
    """新浪国内商品期货日线（9-13 口径；``RB`` → 连续合约 ``RB0``）。"""
    rows = SinaFuturesClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        symbol, bars
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


DEFAULT_FETCHERS: dict[str, SwingFetcher] = {
    GROUP_CRYPTO: crypto_daily,
    GROUP_US: us_daily,
    GROUP_FUTURES: futures_daily,
}


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="每日分析与策略日报（结构快照 + 日线波段 setup）"
    )
    parser.add_argument(
        "--crypto-top", type=int, default=DEFAULT_CRYPTO_TOP, help="加密市值榜取前 N"
    )
    parser.add_argument(
        "--us-top", type=int, default=DEFAULT_US_TOP, help="美股总市值榜取前 N"
    )
    parser.add_argument(
        "--swing-bars",
        type=int,
        default=DEFAULT_SWING_BARS,
        help="波段取最近多少根日线",
    )
    parser.add_argument(
        "--sleep", type=float, default=DEFAULT_SLEEP_S, help="扫描脚本的请求间隔秒"
    )
    parser.add_argument("--out", type=Path, help="写入文件（缺省打到 stdout）")
    parser.add_argument("--json", action="store_true", help="输出机读 JSON")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    """数值下界检查；返回 ``None`` 表示合法。"""
    if args.crypto_top < 1:
        return "--crypto-top 必须 ≥ 1"
    if args.us_top < 1:
        return "--us-top 必须 ≥ 1"
    if args.swing_bars < 1:
        return "--swing-bars 必须 ≥ 1"
    if args.sleep < 0.0:
        return "--sleep 不能为负"
    return None


def _scan_args(
    script: Path, top: int, sleep: float, extra: tuple[str, ...] = ()
) -> tuple[str, ...]:
    """拼扫描子进程的 argv（``--json`` 固定加在最后）。"""
    return (str(script), "--top", str(top), "--sleep", str(sleep), *extra, "--json")


def _universe(fetchers: Mapping[str, SwingFetcher] | None) -> tuple[SwingUniverse, ...]:
    chosen = DEFAULT_FETCHERS if fetchers is None else fetchers
    return (
        SwingUniverse(GROUP_CRYPTO, CRYPTO_PAIRS, chosen[GROUP_CRYPTO]),
        SwingUniverse(GROUP_US, US_SYMBOLS, chosen[GROUP_US]),
        SwingUniverse(GROUP_FUTURES, FUTURES_SYMBOLS, chosen[GROUP_FUTURES]),
    )


def _run_scan_section(
    title: str, command: Sequence[str], runner: ScanRunner
) -> DecisionSection:
    """跑一段结构快照；任何失败都折成段级 ``error``（不抛、不静默）。"""
    try:
        outcome = runner(command)
    except (OSError, subprocess.SubprocessError) as exc:
        LOGGER.warning("扫描启动失败（%s）：%s", title, exc)
        return DecisionSection(title=title, error=f"{type(exc).__name__}: {exc}")
    if outcome.exit_code != 0:
        LOGGER.warning("扫描退出码 %s（%s）", outcome.exit_code, title)
        return DecisionSection(title=title, error=f"exit={outcome.exit_code}")
    try:
        rows = parse_scan_rows(json.loads(outcome.stdout))
    except (ValueError, SnapshotValidationError) as exc:
        LOGGER.warning("扫描输出不可解析（%s）：%s", title, exc)
        return DecisionSection(title=title, error=f"{type(exc).__name__}: {exc}")
    return DecisionSection(title=title, rows=rows, summary=summarize_decisions(rows))


def _swing_rows(universe: Sequence[SwingUniverse], bars: int) -> tuple[SwingRow, ...]:
    """按 universe 逐标取数；单标失败折成 ``error`` 行，不阻断。"""
    rows: list[SwingRow] = []
    for item in universe:
        rows.extend(_one_swing_row(item, symbol, bars) for symbol in item.symbols)
    return tuple(rows)


def _one_swing_row(item: SwingUniverse, symbol: str, bars: int) -> SwingRow:
    try:
        series = item.fetch(symbol, bars)
        return swing_row(item.group, symbol, series)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("波段取数失败（%s %s）：%s", item.group, symbol, exc)
        return failure_swing_row(item.group, symbol, f"{type(exc).__name__}: {exc}")


def _produced(sections: Sequence[DecisionSection], swing: Sequence[SwingRow]) -> bool:
    """是否产出可用内容：任一段无 ``error``，或有一行非 ``error`` 的波段。"""
    if any(section.error is None for section in sections):
        return True
    return any(row.error is None for row in swing)


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: ScanRunner = run_scan,
    fetchers: Mapping[str, SwingFetcher] | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> int:
    """组装并输出日报；退出码见模块 docstring（D5）。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    now = clock()
    sections = (
        _run_scan_section(
            CRYPTO_TITLE.format(top=args.crypto_top),
            _scan_args(SPOT_SCAN, args.crypto_top, args.sleep),
            runner,
        ),
        _run_scan_section(
            US_TITLE.format(top=args.us_top),
            _scan_args(US_SCAN, args.us_top, args.sleep, ("--verify", "off")),
            runner,
        ),
    )
    swing = _swing_rows(_universe(fetchers), args.swing_bars)
    report = DailyReport(
        meta=ReportMeta(
            title=f"每日分析与策略日报 · {now.date().isoformat()}",
            generated_at=now.strftime(STAMP_FORMAT),
        ),
        sections=sections,
        swing=swing,
        notes=DISCLAIMER_LINES,
    )
    text = render_json(report) if args.json else render_markdown(report)
    _emit(args.out, text)
    return EXIT_OK if _produced(sections, swing) else EXIT_ALL_FAILED


def _emit(out: Path | None, text: str) -> None:
    """写到 stdout 或文件（UTF-8、``newline="\\n"``，父目录按需创建）。"""
    if out is None:
        sys.stdout.write(text + "\n")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
