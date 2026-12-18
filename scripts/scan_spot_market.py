"""Binance 现货「市值 Top-N」多空结构快照扫描（卡 8-2，零 API key）。

用法：
    uv run python scripts/scan_spot_market.py --top 20
    uv run python scripts/scan_spot_market.py --top 20 --json

口径（卡 8-2 D1/D3/D4）：
- **排名**来自 CoinLore（`api.coinlore.net/api/tickers/`，`market_cap_usd` 降序）——只用它排名；
- **过滤**：稳定币（`STABLE_BASES`）与包装/质押重复品（`WRAPPER_SYMBOLS`）显式剔除；
- **可交易性**：只保留 Binance 现货有 `<SYM>USDT` 的（`/api/v3/ticker/24hr` 的 symbol 集合）；
- **判定**：每个 symbol 取最近 `--bars` 根 1h → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`；
  参数用 8-1 的 `spot_params`（`fuel_source=volume_profile`）；
- **缺数据如实标注**：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`。

⚠️ 这是**观察清单**，不是已验证策略（7-x 的默认阈值在 BTC 1h 回测上是 FAIL）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import Bar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError, history
from structure_sentinel.services.adapters.binance_spot import spot_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.sources.binance import (
    DEFAULT_BASE_URL,
    HttpxJsonTransport,
    JsonTransport,
    fetch_json,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
COINLORE_URL = "https://api.coinlore.net/api/tickers/"
BINANCE_EXCHANGE_INFO_URL = f"{DEFAULT_BASE_URL}/api/v3/exchangeInfo"
QUOTE_ASSET = "USDT"
TRADING_STATUS = "TRADING"
MS_PER_HOUR = 3_600_000
INTERVAL_MS: dict[str, int] = {
    "15m": 900_000,
    "1h": MS_PER_HOUR,
    "4h": 4 * MS_PER_HOUR,
    "1d": 24 * MS_PER_HOUR,
}
DEFAULT_TOP = 20
DEFAULT_BARS = 200
DEFAULT_INTERVAL = "1h"
DEFAULT_SLEEP_S = 1.5
# 至少要 168 根（volume_profile 回看）+ 余量，否则 L3 代理会退化
MIN_BARS = 200
# 请求窗口右端多要几根（交易所可能少给 1 根），保证 `rows[-count:]` 仍够 count 根
BUFFER_BARS = 5
# 稳定币：市值榜前 20 常年占 3–5 个位（USDT/USDC/USDe/DAI…），必须显式剔除
STABLE_BASES: frozenset[str] = frozenset(
    {
        "USDT",
        "USDC",
        "USDE",
        "DAI",
        "USDS",
        "FDUSD",
        "TUSD",
        "USDP",
        "BUSD",
        "GUSD",
        "PYUSD",
        "RLUSD",
        "USDD",
        "U",
        "USD1",
    }
)
# 包装/质押重复品：只是 BTC/ETH 的影子，不该占「币种」名额
WRAPPER_SYMBOLS: frozenset[str] = frozenset(
    {
        "WBTC",
        "WETH",
        "STETH",
        "WSTETH",
        "WBETH",
        "CBETH",
        "RETH",
        "WBNB",
        "WSOL",
        "JITOSOL",
        "MSOL",
        "BNSOL",
    }
)


@dataclass(frozen=True, slots=True)
class Candidate:
    """一个通过过滤的候选：基础币 + Binance 现货对 + 市值（USD）。"""

    base: str
    pair: str
    market_cap_usd: float


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Binance 现货市值 Top-N 多空快照（卡 8-2）"
    )
    parser.add_argument(
        "--top", type=int, default=DEFAULT_TOP, help="取市值前 N（默认 20）"
    )
    parser.add_argument(
        "--interval", default=DEFAULT_INTERVAL, choices=tuple(INTERVAL_MS)
    )
    parser.add_argument(
        "--bars",
        type=int,
        default=DEFAULT_BARS,
        help=f"每 symbol 取最近多少根（≥{MIN_BARS}）",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=DEFAULT_SLEEP_S,
        help="每个 symbol 之间的停顿（秒）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON（行数组）")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: JsonTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    client: JsonTransport = transport if transport is not None else HttpxJsonTransport()
    try:
        if args.top < 1:
            raise SnapshotValidationError("top", "top 必须 ≥ 1")
        if args.bars < MIN_BARS:
            raise SnapshotValidationError("bars", f"bars 必须 ≥ {MIN_BARS}")
        candidates = select_candidates(
            fetch_market_caps(client),
            fetch_binance_symbols(client),
            top=args.top,
        )
        rows: list[dict[str, object]] = []
        for index, candidate in enumerate(candidates, start=1):
            if index > 1 and args.sleep > 0.0:
                sleep(args.sleep)
            rows.append(scan_one(index, candidate, client, args.interval, args.bars))
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    text = (
        json.dumps(rows, ensure_ascii=False, indent=2, sort_keys=True)
        if args.json
        else _render(rows)
    )
    sys.stdout.write(text + "\n")
    return EXIT_OK


def fetch_market_caps(transport: JsonTransport) -> list[tuple[str, float]]:
    """CoinLore 市值榜 → (symbol_upper, market_cap_usd) 列表（按市值降序，坏行跳过）。"""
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


def fetch_binance_symbols(transport: JsonTransport) -> frozenset[str]:
    """Binance 现货**可交易**的 USDT 对：`exchangeInfo` 里 ``status=TRADING`` 且 ``quoteAsset=USDT``。

    为什么不用 `ticker/24hr`：「在 ticker 里」不等于能交易——2026-12-18 首次扫描踩到 `XMRUSDT`：
    ticker 里还在（quoteVolume 48 美元、count=1、bid/ask 都是 0），但 `exchangeInfo.status = BREAK`（停牌），
    klines 停在 2024-02，放进来只会得到一条拿不到 K 线的 `decision=ERROR`。
    """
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


def select_candidates(
    market_caps: Sequence[tuple[str, float]],
    binance_symbols: frozenset[str],
    *,
    top: int,
) -> list[Candidate]:
    """按市值降序取前 ``top`` 个「非稳定币 / 非包装品 / Binance 现货有 USDT 对」的币。"""
    selected: list[Candidate] = []
    for base, market_cap in sorted(market_caps, key=lambda item: item[1], reverse=True):
        if base in STABLE_BASES or base in WRAPPER_SYMBOLS:
            continue
        pair = f"{base}USDT"
        if pair not in binance_symbols:
            continue
        selected.append(Candidate(base=base, pair=pair, market_cap_usd=market_cap))
        if len(selected) >= top:
            break
    return selected


def scan_one(
    rank: int,
    candidate: Candidate,
    transport: JsonTransport,
    interval: str,
    bars: int,
) -> dict[str, object]:
    """跑一个 symbol 的「当前一根」判定；失败不抛出，返回 ``decision=ERROR`` 的行（D4）。"""
    row: dict[str, object] = {
        "rank": rank,
        "symbol": candidate.pair,
        "market_cap_usd": candidate.market_cap_usd,
        "funding": "n/a",
        "macro": "n/a",
        "fuel": "volume_profile(proxy)",
    }
    try:
        series = _bars(candidate.pair, transport, interval, bars)
        inputs = build_engine_inputs(series, zones_from_bars=True)
        plan = run_pipeline(
            inputs[-1],
            spot_params(candidate.base.lower(), candidate.pair),
            DEFAULT_THRESHOLDS,
        )
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        row["decision"] = "ERROR"
        row["error"] = f"{type(exc).__name__}: {exc}"
        return row
    row.update(
        {
            "decision": plan.decision,
            "direction": plan.direction,
            "no_trade_reason": plan.no_trade_reason or "-",
            "odds": plan.reasoning.get("layer_5_odds", "-"),
            "reward_risk": _reward_risk(plan),
        }
    )
    return row


def _bars(
    pair: str, transport: JsonTransport, interval: str, count: int
) -> tuple[Bar, ...]:
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    # 多要 5 根余量：因交易所窗口右端可能少 1 根，取 rows[-count:] 后仍是 count 根
    start_ms = end_ms - (count + BUFFER_BARS) * INTERVAL_MS[interval]
    request = history.FetchRequest(
        symbol=pair,
        interval=interval,
        start_ms=start_ms,
        end_ms=end_ms,
        limit=history.PAGE_LIMIT,
        max_pages=2,
    )
    rows = history.fetch_range(transport, request)
    if len(rows) < MIN_BARS:
        raise SnapshotValidationError("bars", f"{pair} 只拿到 {len(rows)} 根 K 线")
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


def _reward_risk(plan: object) -> str:
    """R:R = |止盈距离| ÷ |止损距离|；字段不齐时给 ``-``（不猜）。"""
    entry = getattr(plan, "entry_price", None)
    stop = getattr(plan, "stop_loss", None)
    target = getattr(plan, "take_profit", None)
    if entry is None or stop is None or target is None:
        return "-"
    risk = abs(entry - stop)
    if risk <= 0.0:
        return "-"
    return f"{abs(target - entry) / risk:.2f}"


def _render(rows: Sequence[dict[str, object]]) -> str:
    lines = [
        f"# 卡 8-2 扫描：{len(rows)} 个（按 CoinLore 市值降序；funding/macro 缺、L3=volume_profile 代理）",
        "# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）",
    ]
    for row in rows:
        if row.get("decision") == "ERROR":
            lines.append(
                f"{row['rank']:>2} {row['symbol']:12s} mcap={_mcap(row)}"
                f" decision=ERROR error={row.get('error')}"
            )
            continue
        lines.append(
            f"{row['rank']:>2} {row['symbol']:12s} mcap={_mcap(row)}"
            f" decision={row['decision']} direction={row['direction']}"
            f" reason={row['no_trade_reason']} odds={row['odds']} rr={row['reward_risk']}"
            f" fuel={row['fuel']} funding={row['funding']} macro={row['macro']}"
        )
    ok = sum(1 for row in rows if row.get("decision") != "ERROR")
    trade = sum(1 for row in rows if row.get("decision") == "TRADE")
    lines.append(f"# scanned={len(rows)} ok={ok} error={len(rows) - ok} trade={trade}")
    return "\n".join(lines)


def _mcap(row: dict[str, object]) -> str:
    value = row.get("market_cap_usd")
    return f"{value / 1e9:.2f}B" if isinstance(value, float) else "-"


if __name__ == "__main__":
    raise SystemExit(main())
