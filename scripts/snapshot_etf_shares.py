"""ETF 份额快照（卡 8-17）：stockanalysis ETF 页 → ``data/history/etf_shares/<TICKER>.jsonl``。

用法：
    uv run python scripts/snapshot_etf_shares.py --tickers SPY,QQQ,IVV

做什么：
- 抓 ``stockanalysis.com/etf/<ticker>/`` → 解析 价格 / Assets / Shares Out → ``shares_est = assets_usd / price``；
- 写 JSONL（同日覆盖、原子写），并用上一交易日份额算 ``flow_usd_est = Δshares_est × price``；
- stdout 每个 ticker 一行摘要（单票失败记 ``ERROR`` 并继续）；至少一票成功 → exit 0，否则 2。

口径与精度（卡 8-17 D1/D2）：份额是**估算**（非发行人官方份额）；Assets ±$5M ⇒ 份额 ±~7k（~0.0007%）。
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from structure_sentinel.services.etf_shares import EtfShareSnapshot, record_snapshot
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.stockanalysis import StockAnalysisEtfClient

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
DEFAULT_TICKERS = "SPY,QQQ,IVV"
DEFAULT_OUT_DIR = "data/history/etf_shares"
TIMEOUT_S = 30.0


def _text_transport() -> HttpxTransport:
    """默认传输（测试在此打桩，避免真网络）。"""
    return HttpxTransport(timeout_s=TIMEOUT_S)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ETF 份额快照（估算份额 + 日度净流入）"
    )
    parser.add_argument(
        "--tickers", default=DEFAULT_TICKERS, help="逗号分隔的 ETF 代码"
    )
    parser.add_argument("--day", help="快照日 YYYY-MM-DD（默认今天 UTC）")
    parser.add_argument("--out-dir", type=Path, default=Path(DEFAULT_OUT_DIR))
    parser.add_argument("--base-url", help="覆盖页面 URL 模板（测试用）")
    return parser.parse_args(argv)


def _tickers(raw: str) -> tuple[str, ...]:
    return tuple(part.strip().upper() for part in raw.split(",") if part.strip())


def _resolve_day(text: str | None) -> date:
    if text:
        return date.fromisoformat(text)
    return datetime.now(timezone.utc).date()


def _flow_text(flow: float | None) -> str:
    return "None" if flow is None else f"{flow:.2f}"


def _one(
    client: StockAnalysisEtfClient, ticker: str, out_dir: Path, day: str
) -> EtfShareSnapshot:
    facts = client.fetch(ticker)
    return record_snapshot(out_dir / f"{ticker}.jsonl", day=day, facts=facts)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        day = _resolve_day(args.day)
    except ValueError as exc:
        sys.stderr.write(f"--day 不是合法日期：{exc}\n")
        return EXIT_INPUT_ERROR
    tickers = _tickers(args.tickers)
    if not tickers:
        sys.stderr.write("--tickers 为空\n")
        return EXIT_INPUT_ERROR
    transport = _text_transport()
    client = StockAnalysisEtfClient(
        transport, **({"url_template": args.base_url} if args.base_url else {})
    )
    day_text = day.isoformat()
    succeeded = 0
    for ticker in tickers:
        try:
            snapshot = _one(client, ticker, args.out_dir, day_text)
        except (DataSourceError, ValueError, OSError) as exc:
            sys.stdout.write(f"ticker={ticker} ERROR: {exc}\n")
            continue
        succeeded += 1
        sys.stdout.write(
            f"ticker={ticker} day={snapshot.day} shares_est={snapshot.shares_est:.2f} "
            f"flow_usd_est={_flow_text(snapshot.flow_usd_est)}\n"
        )
    return EXIT_OK if succeeded else EXIT_INPUT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
