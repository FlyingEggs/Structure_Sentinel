"""卡 9-51 读数：扫荡事件 → 反转率 vs 基线（Binance 公共 K 线，零 key）。

用法::

    uv run python scripts/sweep_stats.py --symbols BTCUSDT,ETHUSDT --interval 1h --bars 3000 \
        --out docs/reports/card-9-51-sweep-stats.md

口径（卡 9-51 D1/D2）：
- 两种扫荡：`swing_sweep`（刺破前 20 根极值）与 `band_sweep`（刺破 volume_profile 最近一带）；
- 反转 = 上方扫荡后 ``horizon`` 根收益 < 0 / 下方扫荡后 > 0；
- 基线 = 同一 horizon 上**全体 K 线**的同向比例（同一段样本、同一 horizon）；
- 顺带读一次 **衰减** 的效果：`decay_half_life_bars=0` vs `48`（只打印总量，不改默认）。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sources.volume_profile import build_zones
from structure_sentinel.services.sweep_events import (
    BAND_LOOKBACK_BARS,
    DEFAULT_HORIZON,
    SweepEvent,
    SweepStats,
    all_sweeps,
    summarize,
)

MS_PER_HOUR = 3_600_000
MS_PER_DAY = 86_400_000
INTERVALS: dict[str, int] = {"1h": MS_PER_HOUR, "4h": 4 * MS_PER_HOUR, "1d": MS_PER_DAY}
MAX_PAGES = 5
DECAY_HALF_LIFE_BARS = 48
EXIT_OK = 0
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="卡 9-51：扫荡事件反转率 vs 基线")
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT")
    parser.add_argument("--interval", choices=sorted(INTERVALS), default="1h")
    parser.add_argument("--bars", type=int, default=3000)
    parser.add_argument("--horizon", type=int, default=DEFAULT_HORIZON)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def load_bars(
    symbol: str, interval: str, bars: int, now_ms: int
) -> tuple[PriceBar, ...]:
    """Binance 公共 K 线 → ``PriceBar``（升序、只要 close/high/low/volume）。"""
    step = INTERVALS[interval]
    request = FetchRequest(
        symbol=symbol,
        interval=interval,
        start_ms=now_ms - bars * step,
        end_ms=now_ms,
        limit=PAGE_LIMIT,
        max_pages=MAX_PAGES,
    )
    rows = fetch_range(HttpxJsonTransport(), request)
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def decay_reading(bars: Sequence[PriceBar]) -> dict[str, float]:
    """同一段 K 线：不衰减 vs 半衰期 48 根的「剩余燃料」总量（读 D 提醒的力度）。"""
    window = bars[-BAND_LOOKBACK_BARS:]
    price = bars[-1].close
    plain = build_zones(window, price, decay_half_life_bars=0)
    decayed = build_zones(window, price, decay_half_life_bars=DECAY_HALF_LIFE_BARS)
    return {
        "zones": float(len(plain)),
        "remaining_plain_usd": sum(zone.remaining_usd for zone in plain),
        "remaining_decayed_usd": sum(zone.remaining_usd for zone in decayed),
        "decayed_zones": float(sum(1 for zone in decayed if zone.consumed_ratio > 0.0)),
    }


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def _pp(value: float | None) -> str:
    return "—" if value is None else f"{value:+.1f}pp"


def render_markdown(
    rows: Sequence[tuple[str, str, tuple[SweepStats, ...]]],
    decays: Sequence[tuple[str, str, dict[str, float]]],
    *,
    stamp: str,
    horizon: int,
) -> str:
    """读数的 Markdown 表（每个 symbol × interval 一段）。"""
    lines = [
        f"# 卡 9-51 读数 · 扫荡事件反转率 vs 基线（horizon={horizon} 根）",
        "",
        f"- 生成时间（UTC）：{stamp}",
        "- 数据：Binance 公共 K 线（零 key）；`swing_sweep` = 刺破前 20 根极值，"
        "`band_sweep` = 刺破 `volume_profile` 最近一档成交密集带（**代理，不是真清算带**）",
        "- 反转 = 上方扫荡后 horizon 根收益 < 0 / 下方扫荡后 > 0；基线 = 同期全体 K 线的同向比例",
        "",
    ]
    for symbol, interval, stats in rows:
        lines.extend([f"## {symbol} · {interval}", ""])
        lines.extend(_stats_table(stats))
        lines.append("")
    lines.extend(
        ["## 衰减读数（D 提醒的力度：同一段窗口，不衰减 vs 半衰期 48 根）", ""]
    )
    lines.extend(_decay_table(decays))
    lines.append("")
    return "\n".join(lines)


def _stats_table(stats: Sequence[SweepStats]) -> list[str]:
    lines = [
        "| kind | side | 事件数 | 反转数 | 反转率 | 基线 | 差值 |",
        "|---|---|---|---|---|---|---|",
    ]
    lines.extend(
        f"| {row.kind} | {row.side} | {row.events} | {row.reversals} | "
        f"{_pct(row.reversal_rate)} | {_pct(row.baseline_rate)} | {_pp(row.edge_pp)} |"
        for row in stats
    )
    return lines


def _decay_table(decays: Sequence[tuple[str, str, dict[str, float]]]) -> list[str]:
    lines = [
        "| symbol | interval | 带数 | 剩余（不衰减）| 剩余（半衰期 48）| 被衰减的带 |",
        "|---|---|---|---|---|---|",
    ]
    for symbol, interval, data in decays:
        lines.append(
            f"| {symbol} | {interval} | {data['zones']:.0f} | "
            f"${data['remaining_plain_usd']:,.0f} | ${data['remaining_decayed_usd']:,.0f} | "
            f"{data['decayed_zones']:.0f} |"
        )
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.bars < BAND_LOOKBACK_BARS + args.horizon:
        sys.stderr.write(f"--bars 必须 ≥ {BAND_LOOKBACK_BARS + args.horizon}\n")
        return EXIT_INPUT_ERROR
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    stamp = datetime.now(timezone.utc).strftime(STAMP_FORMAT)
    rows: list[tuple[str, str, tuple[SweepStats, ...]]] = []
    decays: list[tuple[str, str, dict[str, float]]] = []
    payload: list[dict[str, object]] = []
    for symbol in [part.strip() for part in args.symbols.split(",") if part.strip()]:
        bars = load_bars(symbol, args.interval, args.bars, now_ms)
        events: tuple[SweepEvent, ...] = all_sweeps(bars)
        stats = summarize(bars, events, horizon=args.horizon)
        rows.append((symbol, args.interval, stats))
        decay = decay_reading(bars)
        decays.append((symbol, args.interval, decay))
        payload.append(
            {
                "symbol": symbol,
                "interval": args.interval,
                "bars": len(bars),
                "events": len(events),
                "stats": [asdict(item) for item in stats],
                "decay": decay,
            }
        )
    text = render_markdown(rows, decays, stamp=stamp, horizon=args.horizon)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    out = json.dumps(payload, ensure_ascii=False, indent=2) if args.json else text
    sys.stdout.write(out + "\n")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
