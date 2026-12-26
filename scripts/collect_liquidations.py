"""卡 9-54：Binance 清算流采集器（**只采集、不接信号**）。

用法::

    uv run python scripts/collect_liquidations.py --minutes 60
    uv run python scripts/collect_liquidations.py --minutes 2 --out-dir data/liquidations

口径：

- 源：Binance USDⓈ-M ``!forceOrder@arr``（免费、**只有实时**）⇒ 按天 append-only 落盘
  ``<out-dir>/YYYY-MM-DD.jsonl``（**gitignore**，一行一条：``ts/symbol/side/price/qty``）；
- **只采集**（D4）：不进 adapter / 引擎 / 提醒；3 个月后再按 9-51 同口径统计真清算带；
- 断线自动重连（退避 ``RECONNECT_BACKOFF_S``）；坏帧跳过并告警（不静默吞）；
- ``--minutes`` 到时即停（本机可控）；``--max-events`` 到量即停（0 = 不限）。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, TypedDict

from structure_sentinel.services.sources.binance_forceorder import (
    DEFAULT_WS_URL,
    ForceOrderStream,
    LiquidationEvent,
)

SECONDS_PER_MINUTE = 60.0
MS_PER_SECOND = 1000.0
EXIT_OK = 0
EXIT_INPUT_ERROR = 2
TOP_SYMBOLS = 5
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DEFAULT_OUT_DIR = Path("data/liquidations")


class CollectSummary(TypedDict):
    """一轮采集的统计（``--json`` 直接打这个形状）。"""

    batches: int
    events: int
    bytes: int
    notional_usd: float
    top_symbols: list[tuple[str, int]]


class _EventStream(Protocol):
    """采集循环要的最小能力（测试注入假流）。"""

    def events(
        self, *, max_seconds: float
    ) -> Iterable[tuple[LiquidationEvent, ...]]: ...


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="卡 9-54：Binance 清算流采集器（只采集）"
    )
    parser.add_argument("--minutes", type=float, default=60.0)
    parser.add_argument("--max-events", type=int, default=0, dest="max_events")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, dest="out_dir")
    parser.add_argument("--url", default=DEFAULT_WS_URL)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.minutes <= 0.0:
        return "--minutes 必须 > 0"
    if args.max_events < 0:
        return "--max-events 不能为负"
    return None


def _day_of(event_ms: int) -> str:
    """事件时间（毫秒）→ UTC 日期 ``YYYY-MM-DD``（按天分文件）。"""
    return (
        datetime.fromtimestamp(event_ms / MS_PER_SECOND, tz=timezone.utc)
        .date()
        .isoformat()
    )


def append_events(events: Sequence[LiquidationEvent], out_dir: Path) -> int:
    """把事件按天 append 到 ``<out_dir>/<day>.jsonl``；返回写入字节数。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    by_day: dict[str, list[str]] = {}
    for event in events:
        by_day.setdefault(_day_of(event.event_ms), []).append(
            json.dumps(event.as_row(), ensure_ascii=False)
        )
    written = 0
    for day, lines in sorted(by_day.items()):
        path = out_dir / f"{day}.jsonl"
        text = "\n".join(lines) + "\n"
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        written += len(text.encode("utf-8"))
    return written


def collect(
    stream: _EventStream, *, max_seconds: float, out_dir: Path, max_events: int
) -> CollectSummary:
    """跑一轮采集并返回统计（批数 / 事件数 / 写入字节 / 头部品种 / 名义额）。"""
    batches = 0
    events = 0
    written = 0
    notional = 0.0
    symbols: Counter[str] = Counter()
    for batch in stream.events(max_seconds=max_seconds):
        if not batch:
            continue
        batches += 1
        events += len(batch)
        notional += sum(event.notional_usd for event in batch)
        symbols.update(event.symbol for event in batch)
        written += append_events(batch, out_dir)
        if max_events and events >= max_events:
            break
    return {
        "batches": batches,
        "events": events,
        "bytes": written,
        "notional_usd": notional,
        "top_symbols": symbols.most_common(TOP_SYMBOLS),
    }


def render_text(summary: CollectSummary, *, out_dir: Path, stamp: str) -> str:
    top = (
        ", ".join(f"{name}×{count}" for name, count in summary["top_symbols"])
        or "（无）"
    )
    return "\n".join(
        [
            f"清算流采集完成  {stamp}",
            f"落盘目录  : {out_dir}",
            f"消息批/事件: {summary['batches']} / {summary['events']}",
            f"写入字节  : {summary['bytes']}",
            f"名义额合计: ${summary['notional_usd']:,.0f}",
            f"头部品种  : {top}",
        ]
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    stream: _EventStream | None = None,
    clock: datetime | None = None,
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    runner = stream if stream is not None else ForceOrderStream(url=args.url)
    stamp = (clock or datetime.now(timezone.utc)).strftime(STAMP_FORMAT)
    try:
        summary = collect(
            runner,
            max_seconds=args.minutes * SECONDS_PER_MINUTE,
            out_dir=args.out_dir,
            max_events=args.max_events,
        )
    except KeyboardInterrupt:  # pragma: no cover - 交互式中断，本机手测
        sys.stderr.write("已中断（已写入的部分保留）\n")
        return EXIT_OK
    text = (
        json.dumps(summary, ensure_ascii=False, indent=2)
        if args.json
        else render_text(summary, out_dir=args.out_dir, stamp=stamp)
    )
    sys.stdout.write(text + "\n")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
