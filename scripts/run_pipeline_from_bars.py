"""用 Binance **现货** K 线即时跑一次十层引擎（零 API key；卡 8-1）。

用法：
    uv run python scripts/run_pipeline_from_bars.py --instrument paxg
    uv run python scripts/run_pipeline_from_bars.py --instrument nvda_b --bars 300 --json

口径（卡 8-1 D4）：
- 只打 ``data-api.binance.vision`` 的公开 klines（`services.history.fetch_range`）；
- 每根 bar 的 ``EngineInput`` 由 `services.backtest_inputs.build_engine_inputs` 现算
  （定长尾随窗口 + ``volume_profile`` 代理），与回测**同一条装配路径**，我们只取**最后一根**；
- 不读 ``COINGLASS_API_KEY`` / ``FRED_API_KEY``：拿不到的宏观 / 资金 / 事件如实留空，由引擎自己降级。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timezone

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import Bar, TradePlan
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError, history
from structure_sentinel.services.adapters import available_instruments, get_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.sources.binance import (
    HttpxJsonTransport,
    JsonTransport,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
MS_PER_HOUR = 3_600_000
# 2 × ADX(14)：engine/layers/market_state.py 的最小样本要求（低于它 L0.5 直接返回 None）
MIN_BARS = 28
DEFAULT_BARS = 200
DEFAULT_PAGES = 2
DEFAULT_INTERVAL = "1h"
INTERVAL_MS: dict[str, int] = {
    "15m": 900_000,
    "1h": MS_PER_HOUR,
    "4h": 4 * MS_PER_HOUR,
    "1d": 24 * MS_PER_HOUR,
}


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Binance 现货 K 线即时判定（卡 8-1）")
    parser.add_argument(
        "--instrument",
        required=True,
        choices=available_instruments(),
        help="品种标识（对应 data/instruments/<instrument>.json）",
    )
    parser.add_argument(
        "--interval", default=DEFAULT_INTERVAL, choices=tuple(INTERVAL_MS)
    )
    parser.add_argument(
        "--bars", type=int, default=DEFAULT_BARS, help="取最近多少根 K 线（≥28）"
    )
    parser.add_argument(
        "--pages", type=int, default=DEFAULT_PAGES, help="最多翻几页（每页 1000 根）"
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出 TradePlan")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None, *, transport: JsonTransport | None = None
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        params = get_params(args.instrument)
        bars = _bars(
            symbol=params.symbol,
            interval=args.interval,
            count=args.bars,
            pages=args.pages,
            transport=transport,
        )
        inputs = build_engine_inputs(
            bars,
            zones_from_bars=True,
            bins=params.fuel_bins,
            zones_lookback=params.fuel_lookback_bars,
        )
        plan = run_pipeline(inputs[-1], params, DEFAULT_THRESHOLDS)
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    sys.stdout.write(_render(plan, as_json=args.json) + "\n")
    return EXIT_OK


def _bars(
    *,
    symbol: str,
    interval: str,
    count: int,
    pages: int,
    transport: JsonTransport | None,
) -> tuple[Bar, ...]:
    """抓最近的 ``count`` 根 klines 并翻成 ``Bar``（时间戳用 UTC ISO8601，与回测同格式）。"""
    if count < MIN_BARS:
        raise SnapshotValidationError(
            "bars", f"至少需要 {MIN_BARS} 根 K 线（拿到 {count}）"
        )
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    start_ms = end_ms - count * INTERVAL_MS[interval]
    request = history.FetchRequest(
        symbol=symbol,
        interval=interval,
        start_ms=start_ms,
        end_ms=end_ms,
        limit=history.PAGE_LIMIT,
        max_pages=pages,
    )
    rows = history.fetch_range(
        transport if transport is not None else HttpxJsonTransport(), request
    )
    if len(rows) < MIN_BARS:
        raise SnapshotValidationError(
            "bars", f"K 线不足：{symbol} 只拿到 {len(rows)} 根（< {MIN_BARS}）"
        )
    return tuple(
        Bar(
            timestamp=row.timestamp,
            open=row.open,
            high=row.high,
            low=row.low,
            close=row.close,
            volume=row.volume,
        )
        for row in rows[-count:]
    )


def _render(plan: TradePlan, *, as_json: bool) -> str:
    if as_json:
        return json.dumps(asdict(plan), ensure_ascii=False, sort_keys=True, default=str)
    lines = [
        f"symbol={plan.symbol} timestamp={plan.timestamp}",
        f"decision={plan.decision} no_trade_reason={plan.no_trade_reason or '-'}",
        f"direction={plan.direction} entry={plan.entry_price} stop={plan.stop_loss}"
        f" target={plan.take_profit}",
        f"size_pct={plan.position_size_pct} leverage={plan.leverage}"
        f" order_type={plan.order_type}",
        f"deadline={plan.max_holding_deadline or '-'} confidence={plan.confidence:.2f}",
    ]
    lines.extend(f"  {key}={value}" for key, value in plan.reasoning.items())
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
