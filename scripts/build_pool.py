"""品种池注册表构建器（卡 9-29；卡 9-32 缩容 us 200→50）：crypto 10 + us 50 + commodity 20 → ``data/pools/watchlist.json``。

用法::

    uv run python scripts/build_pool.py
    uv run python scripts/build_pool.py --us-top 300 --report docs/reports/card-9-29-pool-2026-12-21.md
    uv run python scripts/build_pool.py --crypto-top 0 --us-top 5 --commodity-top 0 --dry-run --json

口径（卡 9-29 D1..D8，详见 docs/task-cards/card-9-29-pool-registry.md）：

- 池 JSON 形状 = 9-28 D1；``pool_registry.build_pool`` 写出前会用 ``bars_pool.parse_pool`` 自检；
- crypto：CoinLore 市值榜 + Binance ``exchangeInfo``（``TRADING`` + ``USDT``）→ 8-2 口径（筛选单点在 ``pool_registry``）；
- us：东财市值排名 ``EastmoneyUsClient.fetch_rankings``（``f13`` 即 market 105/106/107）；
- commodity：新浪期货**根代码**（``RB``），9-19 的窗口均 OI/量门槛 Top-N；
- ``--*-top 0`` 跳过该类；空类不写 assets 键；**三类合计 0 → 退出码 1 且不写文件**；参数非法 → 2；成功 → 0。

注意：这是**待观察池**，不是已验证策略（7-x 默认阈值在加密 1h 回测 FAIL，PF 1.17）。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.bars_pool import PoolEntry
from structure_sentinel.services.commodity_universe import (
    CANDIDATE_CODES,
    DEFAULT_MIN_OI,
    DEFAULT_MIN_VOLUME,
    DEFAULT_WINDOW,
    SORT_KEYS,
    STATUS_SELECTED,
    DailyPoint,
    UniverseRow,
    rank,
    summarize,
)
from structure_sentinel.services.pool_registry import (
    ASSET_COMMODITY,
    ASSET_CRYPTO,
    ASSET_US,
    DEFAULT_COMMODITY_TOP,
    DEFAULT_CRYPTO_TOP,
    DEFAULT_US_TOP,
    build_pool,
    commodity_entries,
    crypto_candidates,
    crypto_entries,
    render_markdown,
    us_selection,
)
from structure_sentinel.services.sources.binance import (
    DEFAULT_BASE_URL,
    HttpxJsonTransport,
    JsonTransport,
    fetch_json,
)
from structure_sentinel.services.sources.eastmoney_us import EastmoneyUsClient
from structure_sentinel.services.sources.http import HttpTextTransport, HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "pools" / "watchlist.json"
EXIT_OK = 0
EXIT_EMPTY = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TIMEOUT_S = 30.0
DEFAULT_SLEEP_S = 0.3
COINLORE_URL = "https://api.coinlore.net/api/tickers/"
BINANCE_EXCHANGE_INFO_URL = f"{DEFAULT_BASE_URL}/api/v3/exchangeInfo"
QUOTE_ASSET = "USDT"
TRADING_STATUS = "TRADING"
TMP_SUFFIX = ".tmp"


class UsPort(Protocol):
    """东财排名要的端口（``HttpxTransport`` / 测试替身都满足）。"""

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True, slots=True)
class FetchOutcome:
    """一类资产的取数结果：入选条目 + 跳过数（us）+ 失败明细（commodity / 其它）。"""

    entries: tuple[PoolEntry, ...]
    skipped: int = 0
    failures: tuple[str, ...] = ()


def market_caps(transport: JsonTransport) -> list[tuple[str, float]]:
    """CoinLore 市值榜 → ``(symbol_upper, market_cap_usd)``（市值降序，坏行跳过；同 8-2 口径）。"""
    payload = fetch_json(transport, COINLORE_URL, params={})
    if not isinstance(payload, dict):
        raise DataSourceError("coinlore.tickers 必须是 JSON 对象")
    rows = payload.get("data")
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        raise DataSourceError("coinlore.tickers.data 必须是数组")
    ranked: list[tuple[str, float]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol", "")).strip().upper()
        try:
            market_cap = float(row.get("market_cap_usd") or 0.0)
        except (TypeError, ValueError):
            continue
        if symbol and market_cap > 0.0:
            ranked.append((symbol, market_cap))
    if not ranked:
        raise DataSourceError("coinlore.tickers.data 为空或没有可用市值")
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked


def trading_symbols(transport: JsonTransport) -> frozenset[str]:
    """Binance 现货可交易的 USDT 对（``exchangeInfo``：``status=TRADING`` 且 ``quoteAsset=USDT``）。"""
    payload = fetch_json(transport, BINANCE_EXCHANGE_INFO_URL, params={})
    if not isinstance(payload, dict):
        raise DataSourceError("binance.exchangeInfo 必须是 JSON 对象")
    rows = payload.get("symbols")
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        raise DataSourceError("binance.exchangeInfo.symbols 必须是数组")
    active: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("status") != TRADING_STATUS or row.get("quoteAsset") != QUOTE_ASSET:
            continue
        symbol = str(row.get("symbol", "")).upper()
        if symbol:
            active.add(symbol)
    return frozenset(active)


def fetch_crypto(*, top: int, transport: JsonTransport | None = None) -> FetchOutcome:
    """crypto：CoinLore 市值榜 + Binance ``exchangeInfo`` → 8-2 口径 Top-N（``<BASE>USDT``）。"""
    io = transport if transport is not None else HttpxJsonTransport(TIMEOUT_S)
    candidates = crypto_candidates(market_caps(io), trading_symbols(io), top=top)
    return FetchOutcome(entries=crypto_entries(candidates))


def fetch_us(*, top: int, transport: UsPort | None = None) -> FetchOutcome:
    """us：东财市值排名 → ``PoolEntry(us, symbol, market)``（``f13`` 即 market）。"""
    io = transport if transport is not None else HttpxTransport(timeout_s=TIMEOUT_S)
    rankings = EastmoneyUsClient(io).fetch_rankings(top)
    selection = us_selection(rankings, top=top)
    return FetchOutcome(entries=selection.entries, skipped=selection.skipped)


def _points(rows: Sequence[Any]) -> tuple[DailyPoint, ...]:
    """把 ``FuturesDailyRow`` 翻成 ``commodity_universe.DailyPoint``（``open_interest`` 缺 → ``None``）。"""
    return tuple(
        DailyPoint(
            date=row.date,
            close=row.close,
            volume=row.volume,
            open_interest=row.open_interest,
        )
        for row in rows
    )


def fetch_commodity(  # noqa: PLR0913  # reason: 商品选择需要 top/window/门槛(2)/排序 + 可注入传输/睡眠/间隔，逐项传参便于单测
    *,
    top: int,
    window: int,
    min_oi: float,
    min_volume: float,
    sort_by: str,
    transport: HttpTextTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    pause_s: float = 0.0,
) -> FetchOutcome:
    """commodity：逐个根代码取新浪期货日线 → 9-19 ``summarize`` → ``rank`` → ``selected`` 根代码。"""
    io: HttpTextTransport = (
        transport if transport is not None else HttpxTransport(timeout_s=TIMEOUT_S)
    )
    client = SinaFuturesClient(io)
    rows: list[UniverseRow] = []
    failures: list[str] = []
    for index, code in enumerate(CANDIDATE_CODES):
        if index and pause_s > 0.0:
            sleep(pause_s)
        try:
            rows.append(
                summarize(code, _points(client.fetch_daily_bars(code, window)), window)
            )
        except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
            LOGGER.warning("取数失败（%s）：%s", code, exc)
            failures.append(f"{code}: {type(exc).__name__}: {exc}")
    ranked = rank(rows, top=top, sort_by=sort_by, min_oi=min_oi, min_volume=min_volume)
    codes = [row.code for row in ranked if row.status == STATUS_SELECTED]
    return FetchOutcome(entries=commodity_entries(codes), failures=tuple(failures))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="品种池注册表构建器（crypto/us/commodity → data/pools/watchlist.json；卡 9-29）"
    )
    parser.add_argument(
        "--crypto-top", type=int, default=DEFAULT_CRYPTO_TOP, dest="crypto_top"
    )
    parser.add_argument("--us-top", type=int, default=DEFAULT_US_TOP, dest="us_top")
    parser.add_argument(
        "--commodity-top", type=int, default=DEFAULT_COMMODITY_TOP, dest="commodity_top"
    )
    parser.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    parser.add_argument("--min-oi", type=float, default=DEFAULT_MIN_OI, dest="min_oi")
    parser.add_argument(
        "--min-volume", type=float, default=DEFAULT_MIN_VOLUME, dest="min_volume"
    )
    parser.add_argument(
        "--sort", choices=SORT_KEYS, default=SORT_KEYS[0], dest="sort_by"
    )
    parser.add_argument("--sleep", type=float, default=DEFAULT_SLEEP_S)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument(
        "--json", action="store_true", help="stdout 输出池 JSON（默认摘要）"
    )
    parser.add_argument(
        "--dry-run", action="store_true", dest="dry_run", help="不写盘，只打印摘要/JSON"
    )
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    """按表检查参数，返回第一条不满足的约束文案（``None`` = 通过）。"""
    checks: tuple[tuple[bool, str], ...] = (
        (args.crypto_top < 0, "--crypto-top 不能为负"),
        (args.us_top < 0, "--us-top 不能为负"),
        (args.commodity_top < 0, "--commodity-top 不能为负"),
        (
            args.crypto_top == 0 and args.us_top == 0 and args.commodity_top == 0,
            "三类都跳过（--crypto-top/--us-top/--commodity-top 至少一个 > 0）",
        ),
        (args.window < 1, "--window 必须 ≥ 1"),
        (args.min_oi < 0.0, "--min-oi 不能为负"),
        (args.min_volume < 0.0, "--min-volume 不能为负"),
        (args.sleep < 0.0, "--sleep 不能为负"),
    )
    for failed, message in checks:
        if failed:
            return message
    return None


def _write_atomic(path: Path, text: str) -> None:
    """原子写：先写 ``<name>.tmp`` 再 ``replace``（同 monitor / batch_bars 的写法）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _run_fetchers(
    args: argparse.Namespace,
    crypto_fetch: Callable[[], FetchOutcome] | None,
    us_fetch: Callable[[], FetchOutcome] | None,
    commodity_fetch: Callable[[], FetchOutcome] | None,
    sleep: Callable[[float], None],
) -> tuple[
    Callable[[], FetchOutcome], Callable[[], FetchOutcome], Callable[[], FetchOutcome]
]:
    """按 ``args`` 把注入（优先）或默认取数装配成三个无参 fetcher。"""

    def run_crypto() -> FetchOutcome:
        if crypto_fetch is not None:
            return crypto_fetch()
        return fetch_crypto(top=args.crypto_top)

    def run_us() -> FetchOutcome:
        if us_fetch is not None:
            return us_fetch()
        return fetch_us(top=args.us_top)

    def run_commodity() -> FetchOutcome:
        if commodity_fetch is not None:
            return commodity_fetch()
        return fetch_commodity(
            top=args.commodity_top,
            window=args.window,
            min_oi=args.min_oi,
            min_volume=args.min_volume,
            sort_by=args.sort_by,
            sleep=sleep,
            pause_s=args.sleep,
        )

    return run_crypto, run_us, run_commodity


def _gather(
    args: argparse.Namespace,
    run_crypto: Callable[[], FetchOutcome],
    run_us: Callable[[], FetchOutcome],
    run_commodity: Callable[[], FetchOutcome],
) -> tuple[FetchOutcome, FetchOutcome, FetchOutcome]:
    """按 ``--*-top`` 决定请求哪些类（0 = 跳过、不调用 fetcher）。"""
    crypto = run_crypto() if args.crypto_top > 0 else FetchOutcome(entries=())
    us = run_us() if args.us_top > 0 else FetchOutcome(entries=())
    commodity = run_commodity() if args.commodity_top > 0 else FetchOutcome(entries=())
    return crypto, us, commodity


def _emit(args: argparse.Namespace, payload: Mapping[str, object], report: str) -> None:
    """stdout 写池 JSON（``--json``）或摘要；非 dry-run 时落盘池与报告。"""
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if not args.dry_run:
        _write_atomic(args.out, text)
        if args.report is not None:
            _write_atomic(args.report, report + "\n")
    sys.stdout.write(text if args.json else report + "\n")


def main(  # noqa: PLR0913  # reason: 公开入口 + 5 个可注入依赖（3 个 fetcher + clock + sleep），便于单测逐项替身
    argv: Sequence[str] | None = None,
    *,
    crypto_fetch: Callable[[], FetchOutcome] | None = None,
    us_fetch: Callable[[], FetchOutcome] | None = None,
    commodity_fetch: Callable[[], FetchOutcome] | None = None,
    clock: Callable[[], datetime] = _utc_now,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """跑一遍品种池构建；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR

    run_crypto, run_us, run_commodity = _run_fetchers(
        args, crypto_fetch, us_fetch, commodity_fetch, sleep
    )
    stamp = clock().strftime(STAMP_FORMAT)
    try:
        crypto_outcome, us_outcome, commodity_outcome = _gather(
            args, run_crypto, run_us, run_commodity
        )
        payload = build_pool(
            crypto=crypto_outcome.entries,
            us=us_outcome.entries,
            commodity=commodity_outcome.entries,
            generated_at=stamp,
        )
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        sys.stderr.write(f"{type(exc).__name__}: {exc}\n")
        return EXIT_EMPTY

    report = render_markdown(
        pool=payload,
        generated_at=stamp,
        requested={
            ASSET_CRYPTO: args.crypto_top,
            ASSET_US: args.us_top,
            ASSET_COMMODITY: len(CANDIDATE_CODES) if args.commodity_top > 0 else 0,
        },
        skipped_us=us_outcome.skipped,
        failures=commodity_outcome.failures,
    )
    _emit(args, payload, report)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
