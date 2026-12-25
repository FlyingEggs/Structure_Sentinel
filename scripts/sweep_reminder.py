"""卡 9-52：扫荡「观察层」提醒读数（候选卡输出，**不是入场信号**）。

用法::

    uv run python scripts/sweep_reminder.py --instruments btc,eth --interval 1h --bars 300 --recent 10

口径（D1/D3）：只对**最近的**扫荡算三态（OI 变化与 taker 比只有当期快照，没有历史）；
每条候选卡固定三行 =「候选衰竭点（只观察）」+「三态=…」+「9-51 读数（无统计优势）」；
本脚本**不进** `decision` / `gate` / `TradePlan`，也不发邮件。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timezone

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sweep_events import SweepEvent, all_sweeps
from structure_sentinel.services.sweep_relay import (
    RELAY_HORIZON,
    RelayVerdict,
    evaluate_relay,
    render_reminder,
)

MS_PER_HOUR = 3_600_000
MS_PER_DAY = 86_400_000
INTERVALS: dict[str, int] = {"1h": MS_PER_HOUR, "4h": 4 * MS_PER_HOUR, "1d": MS_PER_DAY}
MAX_PAGES = 5
IO_ENCODING = "utf-8"
EXIT_OK = 0
EXIT_INPUT_ERROR = 2
DEFAULT_RECENT_BARS = 10
NO_SWEEP_TEXT = "无近期扫荡（最近 {recent} 根内没有 {kind} 事件）"


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="卡 9-52：扫荡观察层提醒（候选卡）")
    parser.add_argument("--instruments", default="btc,eth")
    parser.add_argument("--interval", choices=sorted(INTERVALS), default="1h")
    parser.add_argument("--bars", type=int, default=300)
    parser.add_argument("--recent", type=int, default=DEFAULT_RECENT_BARS)
    parser.add_argument("--horizon", type=int, default=RELAY_HORIZON)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.bars < 2 * args.horizon:
        return f"--bars 必须 ≥ {2 * args.horizon}"
    if args.recent < 1:
        return "--recent 必须 ≥ 1"
    unknown = [
        name for name in _names(args.instruments) if name not in available_instruments()
    ]
    if unknown:
        return f"未知品种：{', '.join(unknown)}"
    return None


def _names(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def load_bars(
    symbol: str, interval: str, bars: int, now_ms: int
) -> tuple[PriceBar, ...]:
    """Binance 公共 K 线 → ``PriceBar``（升序）。"""
    step = INTERVALS[interval]
    rows = fetch_range(
        HttpxJsonTransport(),
        FetchRequest(
            symbol=symbol,
            interval=interval,
            start_ms=now_ms - bars * step,
            end_ms=now_ms,
            limit=PAGE_LIMIT,
            max_pages=MAX_PAGES,
        ),
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def recent_events(bars: Sequence[PriceBar], *, recent: int) -> tuple[SweepEvent, ...]:
    """只保留最近 ``recent`` 根内发生的扫荡（当期快照只对「刚发生的」有意义）。"""
    floor = len(bars) - recent
    return tuple(event for event in all_sweeps(bars) if event.index >= floor)


def funding_of(instrument: str) -> FundingFlowSnapshot | None:
    """免费合约资金面（9-41）：非加密/取不到 → ``None``（三态会如实给 UNKNOWN）。"""
    free_funding = getattr(adapter_for(instrument), "free_funding", None)
    if free_funding is None:
        return None
    try:
        snapshot: FundingFlowSnapshot | None = free_funding()
    except DataSourceError as exc:
        print(f"  资金面不可用（{instrument}）：{exc}", file=sys.stderr)
        return None
    return snapshot


def build_verdicts(
    instrument: str, bars: Sequence[PriceBar], *, recent: int, horizon: int
) -> list[RelayVerdict]:
    """该品种的近期扫荡 → 三态结论（资金面只取一次快照）。"""
    events = recent_events(bars, recent=recent)
    if not events:
        return []
    funding = funding_of(instrument)
    return [
        evaluate_relay(bars, event, funding=funding, horizon=horizon)
        for event in events
    ]


def render_text(
    results: Sequence[tuple[str, list[RelayVerdict]]],
    *,
    interval: str,
    recent: int,
    kind: str,
) -> str:
    """人读输出：每个品种一块（无事件也明说「无近期扫荡」）。"""
    lines: list[str] = [f"扫荡观察层提醒（{kind} · {interval} · 最近 {recent} 根）", ""]
    for instrument, verdicts in results:
        lines.append(f"## {instrument}")
        if not verdicts:
            lines.append(NO_SWEEP_TEXT.format(recent=recent, kind=kind))
        for verdict in verdicts:
            lines.extend(render_reminder(verdict))
        lines.append("")
    return "\n".join(lines)


def _safe_write(text: str) -> None:
    """写 stdout：Windows 控制台（GBK 等）遇到不可编码字符（如 ``⇒``）时**降级替换**，不让进程崩。"""
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or IO_ENCODING
        sys.stdout.write(
            text.encode(encoding, errors="replace").decode(encoding, errors="replace")
        )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    results: list[tuple[str, list[RelayVerdict]]] = []
    for instrument in _names(args.instruments):
        symbol = get_params(instrument).symbol
        bars = load_bars(symbol, args.interval, args.bars, now_ms)
        verdicts = build_verdicts(
            instrument, bars, recent=args.recent, horizon=args.horizon
        )
        results.append((instrument, verdicts))
    if args.json:
        payload = [
            {"instrument": instrument, "verdicts": [asdict(item) for item in verdicts]}
            for instrument, verdicts in results
        ]
        _safe_write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        _safe_write(
            render_text(
                results, interval=args.interval, recent=args.recent, kind="binance"
            )
            + "\n"
        )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
