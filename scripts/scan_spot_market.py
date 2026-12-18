"""Binance 现货「市值 Top-N」多空结构快照扫描（卡 8-2；卡 8-3 起支持每小时轮询）。

用法：
    uv run python scripts/scan_spot_market.py --top 20
    uv run python scripts/scan_spot_market.py --top 20 --json
    uv run python scripts/scan_spot_market.py --loop-hours 1 --state data/scan_watch.json
    uv run python scripts/scan_spot_market.py --loop-hours 0.5 --max-rounds 2   # 冒烟

口径（卡 8-2 D1/D3/D4 + 卡 8-3 D1..D8）：
- **排名**来自 CoinLore（`api.coinlore.net/api/tickers/`，`market_cap_usd` 降序）——只用它排名；
- **过滤**：稳定币（`STABLE_BASES`）与包装/质押重复品（`WRAPPER_SYMBOLS`）显式剔除；
- **可交易性**：只保留 Binance 现货 `<SYM>USDT` 且 `exchangeInfo.status=TRADING` 的
  （停牌的 `XMRUSDT` 在 8-2 首次扫描踩过）；
- **只判已收盘 K 线**（卡 8-3 D2）：`open_time + interval_ms > now` 的最后一根必须丢弃——
  Binance klines 的最后一根是**还在形成**的 bar，残缺量能会让 L6 永远不确认；
- **判定**：最近 `--bars` 根已收盘 K 线 → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`；
  参数用 8-1 的 `spot_params`（`fuel_source=volume_profile`）；
- **轮询**（卡 8-3）：每轮重取市值榜；行带 `change`（`-`/`NEW`/`TO_TRADE`/`TO_<decision>`），
  `TO_TRADE` 打 `# ALERT`；`--state` 可跨单次进程记忆（外部定时用）；
- **缺数据如实标注**：`funding=n/a`（fapi 不可达）、`macro=n/a`（无 FRED key）、`fuel=volume_profile(proxy)`。

注意：这是**待观察池的监控**，不是已验证策略（7-x 的默认阈值在 BTC 1h 回测上是 FAIL，PF 1.17）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import Bar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters.binance_spot import spot_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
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
MS_PER_SECOND = 1000
SECONDS_PER_HOUR = 3600.0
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
DEFAULT_LOOP_HOURS = 0.0
DEFAULT_MAX_ROUNDS = 0
# 至少要 168 根（volume_profile 回看）+ 余量，否则 L3 代理会退化
MIN_BARS = 200
# 请求窗口右端多要 1 根（可能正在形成，卡 8-3 D2）+ 5 根余量（交易所可能少给 1 根）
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
# 变化标记（卡 8-3 D3）
NO_CHANGE = "-"
NEW_MARK = "NEW"
TO_TRADE = "TO_TRADE"
TRADE_DECISION = "TRADE"
ERROR_DECISION = "ERROR"
# 状态文件（卡 8-3 D4）
STATE_VERSION = 1
TMP_SUFFIX = ".tmp"


@dataclass(frozen=True, slots=True)
class Candidate:
    """一个通过过滤的候选：基础币 + Binance 现货对 + 市值（USD）。"""

    base: str
    pair: str
    market_cap_usd: float


@dataclass(frozen=True, slots=True)
class ScanContext:
    """一轮扫描的公共参数（收敛长参数列表，卡 8-3）。"""

    transport: JsonTransport
    interval: str
    bars: int
    now_ms: int


@dataclass(frozen=True, slots=True)
class WatchState:
    """`--state` 文件的内容：上一轮的 symbol → decision 与累计轮号（卡 8-3 D4）。"""

    round: int
    decisions: dict[str, str]


@dataclass(frozen=True, slots=True)
class RoundOutcome:
    """一轮扫描的产物：带 `change` 的行 + `# ALERT` 行 + 给下一轮用的决策表。"""

    rows: tuple[dict[str, object], ...]
    alerts: tuple[str, ...]
    previous: dict[str, str]
    changed: int


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Binance 现货市值 Top-N 多空快照 / 轮询（卡 8-2 + 卡 8-3）"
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
        help=f"每 symbol 取最近多少根已收盘 K 线（≥{MIN_BARS}）",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=DEFAULT_SLEEP_S,
        help="每个 symbol 之间的停顿（秒）",
    )
    parser.add_argument(
        "--json", action="store_true", help="输出 JSON（行数组，仅单轮）"
    )
    parser.add_argument(
        "--loop-hours",
        type=float,
        default=DEFAULT_LOOP_HOURS,
        help="轮询间隔（小时；0 = 只跑一轮，卡 8-3 D1）",
    )
    parser.add_argument(
        "--max-rounds",
        type=int,
        default=DEFAULT_MAX_ROUNDS,
        help="最多跑几轮（0 = 无限；仅循环模式生效）",
    )
    parser.add_argument(
        "--state",
        default=None,
        help="跨轮记忆文件（JSON；不传只在进程内比较，卡 8-3 D4）",
    )
    return parser.parse_args(argv)


def _validate_args(args: argparse.Namespace) -> None:
    if args.top < 1:
        raise SnapshotValidationError("top", "top 必须 ≥ 1")
    if args.bars < MIN_BARS:
        raise SnapshotValidationError("bars", f"bars 必须 ≥ {MIN_BARS}")
    if args.loop_hours < 0.0:
        raise SnapshotValidationError("loop_hours", "--loop-hours 不能为负")
    if args.max_rounds < 0:
        raise SnapshotValidationError("max_rounds", "--max-rounds 不能为负")
    if args.loop_hours > 0.0 and args.json:
        raise SnapshotValidationError(
            "json", "--json 与 --loop-hours 互斥（多轮数组不是合法 JSON）"
        )
    if args.state is not None and not str(args.state).strip():
        raise SnapshotValidationError("state", "--state 不能为空字符串")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: JsonTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = _utcnow,
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    client: JsonTransport = transport if transport is not None else HttpxJsonTransport()
    state_path = Path(args.state) if args.state is not None else None
    try:
        _validate_args(args)
        state = load_watch_state(state_path)
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    previous = dict(state.decisions)
    round_no = state.round
    done = 0
    ok_rounds = 0
    while _more_rounds(args, done):
        if done > 0:
            sleep(args.loop_hours * SECONDS_PER_HOUR)
        round_no += 1
        moment = clock()
        try:
            rows = _scan_round(client, args, sleep, moment)
        except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
            if args.loop_hours <= 0.0:
                sys.stderr.write(f"{exc}\n")
                return EXIT_INPUT_ERROR
            sys.stderr.write(f"# round={round_no} error={exc}\n")
            done += 1
            continue
        outcome = _apply_changes(rows, previous)
        previous = outcome.previous
        ok_rounds += 1
        done += 1
        _emit_round(args, outcome, round_no=round_no, at=_iso(moment))
        if state_path is not None:
            save_watch_state(
                state_path, WatchState(round=round_no, decisions=previous), _iso(moment)
            )
    return EXIT_OK if ok_rounds > 0 else EXIT_INPUT_ERROR


def _more_rounds(args: argparse.Namespace, done: int) -> bool:
    """单次模式只跑 1 轮；循环模式按 `--max-rounds`（0 = 无限）收敛（卡 8-3 D1）。"""
    loop_hours = float(args.loop_hours)
    max_rounds = int(args.max_rounds)
    if loop_hours <= 0.0:
        return done < 1
    return max_rounds == 0 or done < max_rounds


def _iso(moment: datetime) -> str:
    """UTC ISO8601（秒级、Z 结尾；轮次头与状态文件共用同一口径）。"""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_watch_state(path: Path | None) -> WatchState:
    """读取 `--state`；不存在 = 空态；坏文件一律结构化报错（不静默丢记忆，卡 8-3 D4）。"""
    if path is None or not path.is_file():
        return WatchState(round=0, decisions={})
    try:
        raw: Any = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SnapshotValidationError("state", f"状态文件读取失败：{exc}") from exc
    return _state_from_raw(raw)


def _state_from_raw(raw: Any) -> WatchState:
    if not isinstance(raw, dict):
        raise SnapshotValidationError("state", "顶层必须是 JSON 对象")
    version = raw.get("version")
    round_no = raw.get("round")
    decisions = raw.get("decisions")
    if version != STATE_VERSION:
        raise SnapshotValidationError("state", f"version 必须是 {STATE_VERSION}")
    if isinstance(round_no, bool) or not isinstance(round_no, int) or round_no < 0:
        raise SnapshotValidationError("state", "round 必须是非负整数")
    if not isinstance(decisions, dict):
        raise SnapshotValidationError("state", "decisions 必须是 JSON 对象")
    parsed: dict[str, str] = {}
    for symbol, decision in decisions.items():
        if not isinstance(symbol, str) or not isinstance(decision, str):
            raise SnapshotValidationError(
                "state", "decisions 必须是 symbol→decision 字符串映射"
            )
        parsed[symbol] = decision
    return WatchState(round=round_no, decisions=parsed)


def save_watch_state(path: Path, state: WatchState, as_of: str) -> None:
    """原子写入状态（先写临时文件再整体替换，照 `services/state_store.py`）。"""
    payload: dict[str, object] = {
        "version": STATE_VERSION,
        "round": state.round,
        "as_of": as_of,
        "decisions": dict(sorted(state.decisions.items())),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_bytes(json.dumps(payload, ensure_ascii=False).encode())
    tmp.replace(path)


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


def _scan_round(
    transport: JsonTransport,
    args: argparse.Namespace,
    sleep: Callable[[float], None],
    moment: datetime,
) -> list[dict[str, object]]:
    """跑一轮：每轮重取市值榜（D8）→ 逐个 symbol 判定；元数据失败向上抛给 `main` 决定去留。"""
    candidates = select_candidates(
        fetch_market_caps(transport),
        fetch_binance_symbols(transport),
        top=args.top,
    )
    context = ScanContext(
        transport=transport,
        interval=args.interval,
        bars=args.bars,
        now_ms=int(moment.timestamp() * MS_PER_SECOND),
    )
    rows: list[dict[str, object]] = []
    for index, candidate in enumerate(candidates, start=1):
        if index > 1 and args.sleep > 0.0:
            sleep(args.sleep)
        rows.append(scan_one(index, candidate, context))
    return rows


def scan_one(
    rank: int, candidate: Candidate, context: ScanContext
) -> dict[str, object]:
    """跑一个 symbol 的「最后一根已收盘 K 线」判定；失败不抛出，返回 `decision=ERROR` 的行。"""
    row: dict[str, object] = {
        "rank": rank,
        "symbol": candidate.pair,
        "market_cap_usd": candidate.market_cap_usd,
        "funding": "n/a",
        "macro": "n/a",
        "fuel": "volume_profile(proxy)",
        "change": NO_CHANGE,
    }
    try:
        series = _bars(candidate.pair, context)
        inputs = build_engine_inputs(series, zones_from_bars=True)
        plan = run_pipeline(
            inputs[-1],
            spot_params(candidate.base.lower(), candidate.pair),
            DEFAULT_THRESHOLDS,
        )
    except (OSError, ValueError, SnapshotValidationError, DataSourceError) as exc:
        row["decision"] = ERROR_DECISION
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


def _bars(pair: str, context: ScanContext) -> tuple[Bar, ...]:
    """取最近 `bars` 根**已收盘** K 线（卡 8-3 D2：形成中的最后一根必须丢弃）。"""
    interval_ms = INTERVAL_MS[context.interval]
    # 多取 1 根（可能正在形成）+ BUFFER_BARS 余量：交易所窗口右端也可能少给 1 根
    start_ms = context.now_ms - (context.bars + BUFFER_BARS + 1) * interval_ms
    request = FetchRequest(
        symbol=pair,
        interval=context.interval,
        start_ms=start_ms,
        end_ms=context.now_ms,
        limit=PAGE_LIMIT,
        max_pages=2,
    )
    rows = fetch_range(context.transport, request)
    closed = [row for row in rows if row.open_time_ms + interval_ms <= context.now_ms]
    if len(closed) < context.bars:
        raise SnapshotValidationError(
            "bars", f"{pair} 只有 {len(closed)} 根已收盘 K 线（需要 {context.bars}）"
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
        for row in closed[-context.bars :]
    )


def _change_mark(previous: str | None, decision: str) -> str:
    """上一轮 → 本轮的变化标记（卡 8-3 D3）。"""
    if previous is None:
        return NEW_MARK
    if previous == decision:
        return NO_CHANGE
    if decision == TRADE_DECISION:
        return TO_TRADE
    return f"TO_{decision}"


def _apply_changes(
    rows: Sequence[dict[str, object]], previous: Mapping[str, str]
) -> RoundOutcome:
    """给每行打 `change`，并对 `TO_TRADE` 生成 `# ALERT` 行。"""
    alerts: list[str] = []
    decisions: dict[str, str] = {}
    changed = 0
    for row in rows:
        symbol = str(row["symbol"])
        decision = str(row["decision"])
        before = previous.get(symbol)
        mark = _change_mark(before, decision)
        row["change"] = mark
        if mark != NO_CHANGE:
            changed += 1
        if mark == TO_TRADE:
            alerts.append(_alert_line(row, before))
        decisions[symbol] = decision
    return RoundOutcome(
        rows=tuple(rows), alerts=tuple(alerts), previous=decisions, changed=changed
    )


def _alert_line(row: Mapping[str, object], previous: str | None) -> str:
    return (
        f"# ALERT: {row['symbol']} {previous or NO_CHANGE} -> TRADE"
        f" direction={row['direction']} odds={row['odds']} rr={row['reward_risk']}"
    )


def _emit_round(
    args: argparse.Namespace, outcome: RoundOutcome, *, round_no: int, at: str
) -> None:
    if args.json:
        text = json.dumps(
            list(outcome.rows), ensure_ascii=False, indent=2, sort_keys=True
        )
    else:
        text = _render(outcome, round_no=round_no, at=at)
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _render(outcome: RoundOutcome, *, round_no: int, at: str) -> str:
    lines = [
        f"# round={round_no} at={at}",
        f"# 卡 8-3 扫描：{len(outcome.rows)} 个（按 CoinLore 市值降序；funding/macro 缺、"
        "L3=volume_profile 代理）",
        "# 注意：结构快照，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）",
        *outcome.alerts,
    ]
    for row in outcome.rows:
        if row.get("decision") == ERROR_DECISION:
            lines.append(
                f"{row['rank']:>2} {row['symbol']:12s} mcap={_mcap(row)}"
                f" decision=ERROR error={row.get('error')} change={row['change']}"
            )
            continue
        lines.append(
            f"{row['rank']:>2} {row['symbol']:12s} mcap={_mcap(row)}"
            f" decision={row['decision']} direction={row['direction']}"
            f" reason={row['no_trade_reason']} odds={row['odds']} rr={row['reward_risk']}"
            f" fuel={row['fuel']} funding={row['funding']} macro={row['macro']}"
            f" change={row['change']}"
        )
    ok = sum(1 for row in outcome.rows if row.get("decision") != ERROR_DECISION)
    trade = sum(1 for row in outcome.rows if row.get("decision") == TRADE_DECISION)
    lines.append(
        f"# scanned={len(outcome.rows)} ok={ok} error={len(outcome.rows) - ok}"
        f" trade={trade} round={round_no} changed={outcome.changed}"
    )
    return "\n".join(lines)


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


def _mcap(row: dict[str, object]) -> str:
    value = row.get("market_cap_usd")
    return f"{value / 1e9:.2f}B" if isinstance(value, float) else "-"


if __name__ == "__main__":
    raise SystemExit(main())
