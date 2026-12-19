"""东方财富美股「总市值 Top-N」多空结构快照 / 轮询（卡 8-5 加固，零 API key）。

用法：
    uv run python scripts/scan_us_market.py --top 100
    uv run python scripts/scan_us_market.py --top 100 --json
    uv run python scripts/scan_us_market.py --loop-hours 1 --state data/scan_watch_us.json
    uv run python scripts/scan_us_market.py --top 100 --bars-source sina --dedupe cik

口径（卡 8-4 D1..D10 + 卡 8-5 D11..D13）：
- **排名**来自东方财富美股列表（`push2.eastmoney.com/api/qt/clist/get`，`fs=m:105,m:106,m:107`，
  `fid=f20` 按总市值降序，`pz=100` 分页）——`f13` 市场码 105=NASDAQ / 106=NYSE / 107=AMEX；
- **不剔除**双重股权（GOOGL/GOOG、BRK_A/BRK_B）与 ADR：东财列出的每个代码都按独立可交易线计数；
  卡 8-5 用 **SEC 官方代码表**逐行校验（`--verify sec` 默认开）并标注
  `verify=ok|multi_ticker|not_found|unavailable|off` + `sec_cik`/`sec_exchange`/`sec_ticker_count`；
  `--dedupe cik` 可按 CIK 合并同一发行人的多行（默认 `none`，与卡 8-4 行为一致）；
- **日线**（卡 8-5 D12）：`--bars-source auto`（默认）= 东财 → 腾讯（仅 105/106）→ **新浪**；
  行内 `bars_src` 记实际来源；三源全失败才记 `ERROR`，消息里写清每一源各自的原因；
- **判定**：最近 `--bars` 根日线 → `build_engine_inputs(zones_from_bars=True)[-1]` → `run_pipeline`；
  参数用 4-5 的 `us_params`（`US_STOCK`、2x、1.5% 止损）；
- **轮询（同 8-3）**：`--loop-hours`/`--max-rounds`/`--state`；行带 `change`（`-`/`NEW`/`TO_TRADE`/`TO_<decision>`），
  `TO_TRADE` 打 `# ALERT`；每轮重取市值榜；`--json` 与 `--loop-hours` 互斥；
- **缺数据如实标注**：`gex=n/a`（GEX 无免费真实源）、`etf=n/a`（ETF 流向同）、`macro=n/a`、`funding=n/a`、
  `fuel=volume_profile(proxy)`（成交密集区代理，不是清算热图）。

注意：这是**待观察池**，不是已验证策略（7-x 默认阈值在 BTC 1h 回测上是 FAIL，PF 1.17）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.models.contracts import Bar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters.us_stock import us_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.sources.eastmoney_us import (
    EastmoneyUsClient,
    UsDailyRow,
    UsRankRow,
)
from structure_sentinel.services.sources.http import (
    HttpTransport,
    HttpValueTransport,
    HttpxTransport,
)
from structure_sentinel.services.sources.sec_edgar import SecEdgarClient, SecTickerRow
from structure_sentinel.services.sources.sina_us import SinaUsClient
from structure_sentinel.services.sources.tencent_us import (
    SUFFIX_BY_MARKET,
    TencentUsClient,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
MARKET_NAMES: dict[int, str] = {105: "NASDAQ", 106: "NYSE", 107: "AMEX"}
DEFAULT_TOP = 100
DEFAULT_BARS = 250
DEFAULT_BARS_SOURCE = "auto"
SOURCE_AUTO = "auto"
SOURCE_EASTMONEY = "eastmoney"
SOURCE_TENCENT = "tencent"
SOURCE_SINA = "sina"
BARS_SOURCE_CHOICES: tuple[str, ...] = (
    SOURCE_AUTO,
    SOURCE_EASTMONEY,
    SOURCE_TENCENT,
    SOURCE_SINA,
)
SOURCE_LABELS: dict[str, str] = {
    SOURCE_EASTMONEY: "东财",
    SOURCE_TENCENT: "腾讯",
    SOURCE_SINA: "新浪",
}
# 至少要 168 根（volume_profile 回看）+ 余量，否则 L3 代理会退化
MIN_BARS = 200
DEFAULT_SLEEP_S = 0.3
DEFAULT_LOOP_HOURS = 0.0
DEFAULT_MAX_ROUNDS = 0
SECONDS_PER_HOUR = 3600.0
# 变化标记（同 8-3 D3）
NO_CHANGE = "-"
NEW_MARK = "NEW"
TO_TRADE = "TO_TRADE"
TRADE_DECISION = "TRADE"
ERROR_DECISION = "ERROR"
NO_VALUE = "-"
# 状态文件（同 8-3 D4）
STATE_VERSION = 1
TMP_SUFFIX = ".tmp"
# SEC 校验（卡 8-5 D11）
DEFAULT_VERIFY = "sec"
VERIFY_CHOICES: tuple[str, ...] = ("sec", "off")
VERIFY_OFF = "off"
VERIFY_OK = "ok"
VERIFY_MULTI_TICKER = "multi_ticker"
VERIFY_NOT_FOUND = "not_found"
VERIFY_UNAVAILABLE = "unavailable"
# CIK 去重（卡 8-5 D11）
DEFAULT_DEDUPE = "none"
DEDUPE_CHOICES: tuple[str, ...] = ("none", "cik")
DEDUPE_CIK = "cik"
# 多源失败文案（卡 8-5 D12）
BARS_MULTI_FAILURE = "日线多源失败："
BARS_EMPTY = "返回空日线"


@dataclass(frozen=True, slots=True)
class WatchState:
    """`--state` 文件的内容：上一轮的 symbol → decision 与累计轮号。"""

    round: int
    decisions: dict[str, str]


@dataclass(frozen=True, slots=True)
class RoundOutcome:
    """一轮扫描的产物：带 `change` 的行 + `# ALERT` 行 + 给下一轮用的决策表。"""

    rows: tuple[dict[str, object], ...]
    alerts: tuple[str, ...]
    previous: dict[str, str]
    changed: int


@dataclass(frozen=True, slots=True)
class Sources:
    """四类数据源：排名（东财）+ 日线三源（东财 / 腾讯 / 新浪）+ SEC 校验（卡 8-5）。"""

    eastmoney: EastmoneyUsClient
    tencent: TencentUsClient
    sina: SinaUsClient
    sec: SecEdgarClient


@dataclass(frozen=True, slots=True)
class ScanOptions:
    """一轮内所有 symbol 共用的取数/判定参数（收敛长参数列表）。"""

    bars: int
    as_of: date
    bars_source: str
    verify: str


@dataclass(frozen=True, slots=True)
class SecIndex:
    """SEC 官方代码表的两种索引：按代码查 CIK + 每个 CIK 名下有几个 ticker（卡 8-5 D11）。"""

    by_ticker: Mapping[str, SecTickerRow]
    tickers_per_cik: Mapping[int, int]


class _ScanTransport(HttpTransport, HttpValueTransport, Protocol):
    """扫描脚本需要的传输端口：既能取 JSON 对象（东财/腾讯/SEC），也能取 JSON 数组（新浪）。"""


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="东方财富美股「总市值 Top-N」多空快照 / 轮询（卡 8-5）"
    )
    parser.add_argument(
        "--top", type=int, default=DEFAULT_TOP, help="取总市值前 N（默认 100）"
    )
    parser.add_argument(
        "--bars",
        type=int,
        default=DEFAULT_BARS,
        help=f"每 symbol 取最近多少根日线（≥{MIN_BARS}）",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=DEFAULT_SLEEP_S,
        help="每个 symbol 之间的停顿（秒）",
    )
    parser.add_argument(
        "--bars-source",
        default=DEFAULT_BARS_SOURCE,
        choices=BARS_SOURCE_CHOICES,
        help=(
            "日线来源：auto=东财→腾讯(仅 105/106)→新浪 / eastmoney / tencent / sina（单源）"
        ),
    )
    parser.add_argument(
        "--verify",
        default=DEFAULT_VERIFY,
        choices=VERIFY_CHOICES,
        help="SEC 官方代码表校验：sec=校验并标注（默认）/ off=不校验",
    )
    parser.add_argument(
        "--dedupe",
        default=DEFAULT_DEDUPE,
        choices=DEDUPE_CHOICES,
        help="按 SEC CIK 合并同一发行人的多行：none=不去重（默认）/ cik=只留市值最大的一行",
    )
    parser.add_argument(
        "--json", action="store_true", help="输出 JSON（行数组，仅单轮）"
    )
    parser.add_argument(
        "--loop-hours",
        type=float,
        default=DEFAULT_LOOP_HOURS,
        help="轮询间隔（小时；0 = 只跑一轮，同 8-3）",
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
        help="跨轮记忆文件（JSON；不传只在进程内比较）",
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
    transport: _ScanTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = _utcnow,
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    shared = transport if transport is not None else HttpxTransport()
    sources = Sources(
        eastmoney=EastmoneyUsClient(shared),
        tencent=TencentUsClient(shared),
        sina=SinaUsClient(shared),
        sec=SecEdgarClient(shared),
    )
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
            rows = _scan_round(sources, args, sleep, moment)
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
    """单次模式只跑 1 轮；循环模式按 `--max-rounds`（0 = 无限）收敛（同 8-3 D1）。"""
    loop_hours = float(args.loop_hours)
    max_rounds = int(args.max_rounds)
    if loop_hours <= 0.0:
        return done < 1
    return max_rounds == 0 or done < max_rounds


def _iso(moment: datetime) -> str:
    """UTC ISO8601（秒级、Z 结尾；轮次头与状态文件共用同一口径）。"""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_watch_state(path: Path | None) -> WatchState:
    """读取 `--state`；不存在 = 空态；坏文件一律结构化报错（不静默丢记忆）。"""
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


def _scan_round(
    sources: Sources,
    args: argparse.Namespace,
    sleep: Callable[[float], None],
    moment: datetime,
) -> list[dict[str, object]]:
    """跑一轮：每轮重取市值榜（D9）→ SEC 校验（D11，失败降级）→ 去重 → 逐 symbol 判定。"""
    options = ScanOptions(
        bars=args.bars,
        as_of=moment.astimezone(timezone.utc).date(),
        bars_source=str(args.bars_source),
        verify=str(args.verify),
    )
    sec_index = _load_sec_index(sources, options.verify)
    rankings = _select_candidates(
        sources.eastmoney.fetch_rankings(args.top), sec_index, args.dedupe
    )
    rows: list[dict[str, object]] = []
    for index, candidate in enumerate(rankings, start=1):
        if index > 1 and args.sleep > 0.0:
            sleep(args.sleep)
        rows.append(scan_one(index, candidate, sources, options, sec_index))
    return rows


def scan_one(
    rank: int,
    candidate: UsRankRow,
    sources: Sources,
    options: ScanOptions,
    sec_index: SecIndex | None,
) -> dict[str, object]:
    """跑一个 symbol 的「最后一根日线」判定；失败不抛出，返回 `decision=ERROR` 的行。"""
    row: dict[str, object] = {
        "rank": rank,
        "symbol": candidate.symbol,
        "market": MARKET_NAMES.get(candidate.market, str(candidate.market)),
        "name": candidate.name,
        "market_cap_usd": candidate.market_cap_usd,
        "gex": "n/a",
        "etf": "n/a",
        "macro": "n/a",
        "funding": "n/a",
        "fuel": "volume_profile(proxy)",
        "bars_src": NO_CHANGE,
        "change": NO_CHANGE,
    }
    row.update(_verify_fields(candidate.symbol, options.verify, sec_index))
    try:
        daily, bars_src = _fetch_bars(sources, candidate, options)
        row["bars_src"] = bars_src
        series = _to_bars(daily, candidate.symbol, options.bars)
        params = us_params(candidate.symbol.lower(), candidate.symbol)
        inputs = build_engine_inputs(
            series,
            zones_from_bars=True,
            bins=params.fuel_bins,
            zones_lookback=params.fuel_lookback_bars,
        )
        plan = run_pipeline(inputs[-1], params, DEFAULT_THRESHOLDS)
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


def _fetch_bars(
    sources: Sources, candidate: UsRankRow, options: ScanOptions
) -> tuple[tuple[UsDailyRow, ...], str]:
    """按 `--bars-source` 取日线（D10/D12）：单源强制；auto = 东财 → 腾讯(仅 105/106) → 新浪。"""
    chain = _source_chain(options.bars_source, candidate.market)
    if len(chain) == 1:
        source = chain[0]
        return _fetch_from(source, sources, candidate, options), source
    errors: list[str] = []
    for source in chain:
        try:
            rows = _fetch_from(source, sources, candidate, options)
        except (OSError, DataSourceError) as exc:
            errors.append(f"{SOURCE_LABELS[source]}={exc}")
            continue
        if rows:
            return rows, source
        errors.append(f"{SOURCE_LABELS[source]}={BARS_EMPTY}")
    raise DataSourceError(BARS_MULTI_FAILURE + "; ".join(errors))


def _source_chain(bars_source: str, market: int) -> tuple[str, ...]:
    """auto 的来源链：东财总在首位；腾讯只支持 105/106（107 直接跳过，不打无用请求）。"""
    if bars_source != SOURCE_AUTO:
        return (bars_source,)
    chain = [SOURCE_EASTMONEY]
    if market in SUFFIX_BY_MARKET:
        chain.append(SOURCE_TENCENT)
    chain.append(SOURCE_SINA)
    return tuple(chain)


def _fetch_from(
    source: str, sources: Sources, candidate: UsRankRow, options: ScanOptions
) -> tuple[UsDailyRow, ...]:
    """按来源名取一次日线（失败原样抛出，由 `_fetch_bars` 决定是否降级）。"""
    match source:
        case s if s == SOURCE_EASTMONEY:
            return sources.eastmoney.fetch_daily_bars(
                candidate.symbol, candidate.market, options.bars, as_of=options.as_of
            )
        case s if s == SOURCE_TENCENT:
            return sources.tencent.fetch_daily_bars(
                candidate.symbol, candidate.market, options.bars
            )
        case _:
            return sources.sina.fetch_daily_bars(candidate.symbol, options.bars)


def _load_sec_index(sources: Sources, verify: str) -> SecIndex | None:
    """取 SEC 官方代码表建索引；`--verify off` 或取数失败一律 ``None``（不阻塞扫描）。"""
    if verify != DEFAULT_VERIFY:
        return None
    try:
        rows = sources.sec.fetch_ticker_exchanges()
    except (OSError, DataSourceError):
        return None
    tickers_per_cik: dict[int, int] = {}
    for row in rows:
        tickers_per_cik[row.cik] = tickers_per_cik.get(row.cik, 0) + 1
    return SecIndex(
        by_ticker={row.ticker: row for row in rows},
        tickers_per_cik=tickers_per_cik,
    )


def _sec_lookup_key(symbol: str) -> str:
    """东财代码 → SEC 代码：下划线换连字符（``BRK_A`` → ``BRK-A``），其余原样大写。"""
    return symbol.strip().upper().replace("_", "-")


def _verify_fields(
    symbol: str, verify: str, sec_index: SecIndex | None
) -> dict[str, object]:
    """SEC 校验字段：`verify` / `sec_cik` / `sec_exchange` / `sec_ticker_count`。"""
    if verify != DEFAULT_VERIFY:
        return _verify_row(VERIFY_OFF, None, None)
    if sec_index is None:
        return _verify_row(VERIFY_UNAVAILABLE, None, None)
    found = sec_index.by_ticker.get(_sec_lookup_key(symbol))
    if found is None:
        return _verify_row(VERIFY_NOT_FOUND, None, None)
    count = sec_index.tickers_per_cik.get(found.cik, 0)
    state = VERIFY_OK if count <= 1 else VERIFY_MULTI_TICKER
    return _verify_row(state, found, count)


def _verify_row(
    state: str, found: SecTickerRow | None, count: int | None
) -> dict[str, object]:
    return {
        "verify": state,
        "sec_cik": found.cik if found is not None else NO_VALUE,
        "sec_exchange": found.exchange if found is not None else NO_VALUE,
        "sec_ticker_count": count if count is not None else NO_VALUE,
    }


def _select_candidates(
    rankings: Sequence[UsRankRow], sec_index: SecIndex | None, dedupe: str
) -> list[UsRankRow]:
    """`--dedupe cik`：只留每个 CIK 的第一行（东财已按市值降序）；取不到 CIK 的行各自保留。"""
    if dedupe != DEDUPE_CIK:
        return list(rankings)
    seen: set[int] = set()
    kept: list[UsRankRow] = []
    for candidate in rankings:
        cik = _verify_fields(candidate.symbol, DEFAULT_VERIFY, sec_index)["sec_cik"]
        if isinstance(cik, int):
            if cik in seen:
                continue
            seen.add(cik)
        kept.append(candidate)
    return kept


def _to_bars(daily: Sequence[UsDailyRow], symbol: str, bars: int) -> tuple[Bar, ...]:
    """把东财日线翻成 ``Bar``；不足 `bars` 根直接报错（不拿短样本硬跑，D8）。"""
    if len(daily) < bars:
        raise SnapshotValidationError(
            "bars", f"{symbol} 只有 {len(daily)} 根日线（需要 {bars}）"
        )
    return tuple(
        Bar(
            timestamp=item.timestamp,
            open=item.open,
            high=item.high,
            low=item.low,
            close=item.close,
            volume=item.volume,
        )
        for item in daily[-bars:]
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


def _change_mark(previous: str | None, decision: str) -> str:
    """上一轮 → 本轮的变化标记（同 8-3 D3）。"""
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
        f"# 卡 8-5 美股扫描：{len(outcome.rows)} 个（东方财富美股列表，按总市值 f20 降序；"
        "SEC 官方代码表校验 verify=…；gex/etf/macro/funding 缺、L3=volume_profile 代理）",
        "# 注意：待观察池，不是已验证策略（7-x 默认阈值在 BTC 1h 回测 FAIL）",
        *outcome.alerts,
    ]
    for row in outcome.rows:
        if row.get("decision") == ERROR_DECISION:
            lines.append(
                f"{row['rank']:>3} {row['symbol']:10s} {row['market']:6s}"
                f" mcap={_mcap(row)} decision=ERROR error={row.get('error')}"
                f" bars_src={row['bars_src']} verify={row['verify']}"
                f" cik={row['sec_cik']} change={row['change']}"
            )
            continue
        lines.append(
            f"{row['rank']:>3} {row['symbol']:10s} {row['market']:6s}"
            f" name={row['name']} mcap={_mcap(row)} decision={row['decision']}"
            f" direction={row['direction']} reason={row['no_trade_reason']}"
            f" odds={row['odds']} rr={row['reward_risk']} fuel={row['fuel']}"
            f" gex={row['gex']} etf={row['etf']} macro={row['macro']}"
            f" funding={row['funding']} bars_src={row['bars_src']}"
            f" verify={row['verify']} cik={row['sec_cik']}"
            f" sec_tickers={row['sec_ticker_count']}"
            f" change={row['change']}"
        )
    ok = sum(1 for row in outcome.rows if row.get("decision") != ERROR_DECISION)
    trade = sum(1 for row in outcome.rows if row.get("decision") == TRADE_DECISION)
    lines.append(
        f"# scanned={len(outcome.rows)} ok={ok} error={len(outcome.rows) - ok}"
        f" trade={trade} round={round_no} changed={outcome.changed}"
    )
    return "\n".join(lines)


def _mcap(row: dict[str, object]) -> str:
    value = row.get("market_cap_usd")
    return f"{value / 1e9:.2f}B" if isinstance(value, float) else "-"


if __name__ == "__main__":
    raise SystemExit(main())
