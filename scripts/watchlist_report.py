"""全品种十层日报 v2（卡 9-17）：注册表逐品种 → 十层 + 闸门 + 波段 → 富信息 Markdown / JSON。

用法::

    uv run python scripts/watchlist_report.py
    uv run python scripts/watchlist_report.py --instruments nvda,msft --out /tmp/w.md
    uv run python scripts/watchlist_report.py --out reports/daily.md --out-json reports/daily.json

口径（卡 9-17 D3–D8）：

- 逐品种走 ``app.decision.run_decision``（与 ``--plan`` 同一条组合根：十层 + RiskGate）；
- 加密缺 ``COINGLASS_API_KEY`` 时**回退**「Binance 1h 已收盘 K 线 + volume_profile 代理 + 闸门」（D4），
  行 notes 固定标 ``l3=volume_profile(proxy)`` 与 ``capital(L4 未生效)``；
- 波段（9-15）取数：加密 Binance 1d / 美股新浪美股 / 商品新浪期货（``RB``→``RB0``、``M``→``M0``，**只认主力连续**）；
- 单品种失败不阻断（``error`` 行）；退出码 ``0`` 产出 / ``1`` 全部失败 / ``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from structure_sentinel.app import DecisionRequest, run_decision
from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.contracts import Bar, GateContext, PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.btc import CRYPTO_CONSTRAINTS
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.daily_report import ReportMeta
from structure_sentinel.services.decision import CRYPTO_ASSET_CLASS
from structure_sentinel.services.expectancy import model_setup
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.sources.sina_us import SinaUsClient
from structure_sentinel.services.swing_setups import evaluate_swing_setups
from structure_sentinel.services.watchlist_report import (
    DASH,
    WATCHLIST_NOTES,
    InstrumentRow,
    WatchlistReport,
    render_json,
    render_markdown,
    risk_reward,
)

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SNAPSHOT = ROOT / "data" / "sample_snapshot.json"
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TITLE_TEMPLATE = "全品种十层日报 · {day}"

EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2

COINGLASS_KEY_ENV = "COINGLASS_API_KEY"
ASSET_CLASS_US = "US_STOCK"
ASSET_CLASS_COMMODITY = "COMMODITY"
DEFAULT_SWING_BARS = 400
DEFAULT_WORKERS = 4
CRYPTO_PROXY_BARS = 200
SWING_BUFFER = 5
CRYPTO_BUFFER = 5
TIMEOUT_S = 30.0
MS_PER_DAY = 86_400_000
MS_PER_HOUR = 3_600_000
# 代理口径下确实缺的输入（顺序与 services/decision.py 的 _GAP_FIELDS 一致）
PROXY_GAPS: tuple[str, ...] = ("macro", "events", "capital", "fragility")
PROXY_NOTES: tuple[str, ...] = (
    "l3=volume_profile(proxy)",
    "capital(L4 未生效)",
    "无 COINGLASS_API_KEY → Binance 代理口径",
)


@dataclass(frozen=True, slots=True)
class DecisionOutcome:
    """一次品种判定的结果（组合根视图或代理路径的统一形状）。"""

    decision: str = DASH
    direction: str = DASH
    no_trade_reason: str | None = None
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    position_size_pct: float | None = None
    leverage: float | None = None
    confidence: float | None = None
    gate_status: str = DASH
    gate_reason: str = DASH
    data_gaps: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    error: str | None = None
    reasoning: tuple[tuple[str, str], ...] = ()


Decider = Callable[[str], DecisionOutcome]
SwingHits = Callable[[str, str, int], tuple[str, ...]]


def _failure(exc: BaseException) -> DecisionOutcome:
    return DecisionOutcome(error=f"{type(exc).__name__}: {exc}")


def decide_live(
    instrument: str,
    *,
    api_key: str | None,
    transport: HttpTransport | None,
    clock: Callable[[], datetime],
) -> DecisionOutcome:
    """十层 + 闸门（与 `--plan` 同一条组合根）。"""
    try:
        view = run_decision(
            DecisionRequest(
                snapshot_path=DEFAULT_SNAPSHOT,
                source="live",
                instrument=instrument,
                api_key=api_key,
                transport=transport,
                clock=clock,
            )
        )
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("决策失败（%s）：%s", instrument, exc)
        return _failure(exc)
    return DecisionOutcome(
        decision=view.decision,
        direction=view.direction,
        no_trade_reason=view.no_trade_reason,
        entry=view.entry_price,
        stop_loss=view.stop_loss,
        take_profit=view.take_profit,
        position_size_pct=view.position_size_pct,
        leverage=view.leverage,
        confidence=view.confidence,
        gate_status=view.gate_status,
        gate_reason=view.gate_reason,
        data_gaps=view.data_gaps,
        notes=view.notes,
        reasoning=view.reasoning,
    )


def decide_crypto_proxy(
    instrument: str, *, clock: Callable[[], datetime]
) -> DecisionOutcome:
    """加密无 key 回退（D4）：Binance 1h 已收盘 K → volume_profile 代理 → 闸门。"""
    try:
        adapter = adapter_for(instrument)
        now = clock()
        series = _crypto_hourly(adapter.params.symbol, now)
        inputs = build_engine_inputs(series, zones_from_bars=True)
        engine_input = replace(inputs[-1], constraints=CRYPTO_CONSTRAINTS)
        plan = run_pipeline(engine_input, adapter.params, now=now)
        gate = evaluate_gate(
            plan,
            GateContext(
                params=adapter.params,
                constraints=CRYPTO_CONSTRAINTS,
                session=adapter.session_state(now),
                live=False,
                blackout=False,
            ),
        )
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("代理口径失败（%s）：%s", instrument, exc)
        return _failure(exc)
    executable = gate.adjusted_plan or plan
    return DecisionOutcome(
        decision=executable.decision,
        direction=executable.direction,
        no_trade_reason=executable.no_trade_reason,
        entry=executable.entry_price,
        stop_loss=executable.stop_loss,
        take_profit=executable.take_profit,
        position_size_pct=executable.position_size_pct,
        leverage=executable.leverage,
        confidence=executable.confidence,
        gate_status=gate.status,
        gate_reason=gate.reason,
        data_gaps=PROXY_GAPS,
        notes=PROXY_NOTES,
        reasoning=tuple(executable.reasoning.items()),
    )


def build_decider(
    *,
    api_key: str | None,
    transport: HttpTransport | None,
    clock: Callable[[], datetime],
    live: Callable[..., DecisionOutcome] = decide_live,
    proxy: Callable[..., DecisionOutcome] = decide_crypto_proxy,
) -> Decider:
    """按品种路由：加密无 key → 代理口径；其余（含加密有 key）→ 组合根 live。"""

    def decide(instrument: str) -> DecisionOutcome:
        params = get_params(instrument)
        if params.asset_class == CRYPTO_ASSET_CLASS and not api_key:
            return proxy(instrument, clock=clock)
        return live(instrument, api_key=api_key, transport=transport, clock=clock)

    return decide


def _crypto_hourly(symbol: str, now: datetime) -> tuple[Bar, ...]:
    """Binance 1h 已收盘 K 线（D4；同 8-3 D2 丢弃未收盘的最后一根）。"""
    now_ms = int(now.timestamp() * 1000)
    request = FetchRequest(
        symbol=symbol,
        interval="1h",
        start_ms=now_ms - (CRYPTO_PROXY_BARS + CRYPTO_BUFFER) * MS_PER_HOUR,
        end_ms=now_ms,
        limit=PAGE_LIMIT,
        max_pages=2,
    )
    rows = fetch_range(HttpxJsonTransport(), request)
    closed = [row for row in rows if row.open_time_ms + MS_PER_HOUR <= now_ms]
    if len(closed) < CRYPTO_PROXY_BARS:
        raise SnapshotValidationError(
            "watchlist.crypto_bars",
            f"{symbol} 只有 {len(closed)} 根已收盘 1h K 线（需要 {CRYPTO_PROXY_BARS}）",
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
        for row in closed[-CRYPTO_PROXY_BARS:]
    )


def _crypto_daily(symbol: str, bars: int, now: datetime) -> tuple[PriceBar, ...]:
    """Binance 现货日线（未收盘末根丢弃，同 8-3 D2）。"""
    now_ms = int(now.timestamp() * 1000)
    request = FetchRequest(
        symbol=symbol,
        interval="1d",
        start_ms=now_ms - (bars + SWING_BUFFER) * MS_PER_DAY,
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


def _us_daily(symbol: str, bars: int) -> tuple[PriceBar, ...]:
    rows = SinaUsClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        symbol, bars
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def _futures_daily(symbol: str, bars: int) -> tuple[PriceBar, ...]:
    """新浪期货日线：`RB`→`RB0`、`M`→`M0`（**主力连续**；换月由人工处理）。"""
    rows = SinaFuturesClient(HttpxTransport(timeout_s=TIMEOUT_S)).fetch_daily_bars(
        symbol, bars
    )
    return tuple(
        PriceBar(close=row.close, volume=row.volume, high=row.high, low=row.low)
        for row in rows
    )


def default_swing(
    asset_class: str, symbol: str, bars: int, *, clock: Callable[[], datetime]
) -> tuple[str, ...]:
    """波段命中（9-15 四个 setup）：按资产类分流取日线；金属无日线源 → 空（不猜）。"""
    series = _swing_series(asset_class, symbol, bars, clock())
    if not series:
        return ()
    hits = evaluate_swing_setups(series)
    return tuple(f"{hit.name}/{hit.direction}" for hit in hits)


def _swing_series(
    asset_class: str, symbol: str, bars: int, now: datetime
) -> tuple[PriceBar, ...]:
    if asset_class == CRYPTO_ASSET_CLASS:
        return _crypto_daily(symbol, bars, now)
    if asset_class == ASSET_CLASS_US:
        return _us_daily(symbol, bars)
    if asset_class == ASSET_CLASS_COMMODITY:
        return _futures_daily(symbol, bars)
    return ()


def build_row(
    instrument: str, *, decide: Decider, swing: SwingHits, bars: int
) -> InstrumentRow:
    """组装一只品种的行：判定 → R:R/幅度；波段单独取，失败只让命中为空（不阻断）。"""
    params = get_params(instrument)
    outcome = decide(instrument)
    reward = risk_reward(outcome.entry, outcome.stop_loss, outcome.take_profit)
    model = model_setup(
        outcome.entry,
        outcome.stop_loss,
        outcome.take_profit,
        outcome.direction,
        risk_pct=reward.risk_pct,
        reward_pct=reward.reward_pct,
    )
    try:
        hits = swing(params.asset_class, params.symbol, bars)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("波段取数失败（%s）：%s", instrument, exc)
        hits = ()
    return InstrumentRow(
        instrument=instrument,
        asset_class=params.asset_class,
        symbol=params.symbol,
        decision=outcome.decision,
        direction=outcome.direction,
        no_trade_reason=outcome.no_trade_reason,
        entry=outcome.entry,
        stop_loss=outcome.stop_loss,
        take_profit=outcome.take_profit,
        reward_risk=reward.reward_risk,
        risk_pct=reward.risk_pct,
        reward_pct=reward.reward_pct,
        position_size_pct=outcome.position_size_pct,
        leverage=outcome.leverage,
        confidence=outcome.confidence,
        gate_status=outcome.gate_status,
        gate_reason=outcome.gate_reason,
        data_gaps=outcome.data_gaps,
        swing_hits=hits,
        notes=outcome.notes,
        error=outcome.error,
        reasoning=outcome.reasoning,
        model=model,
    )


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="全品种十层日报 v2（注册表逐品种：十层 + 闸门 + 波段）"
    )
    parser.add_argument("--instruments", help="逗号分隔的品种子集（缺省 = 注册表全部）")
    parser.add_argument("--swing-bars", type=int, default=DEFAULT_SWING_BARS)
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"并发抓取品种数（默认 {DEFAULT_WORKERS}；卡 9-36 阶段 D）",
    )
    parser.add_argument("--out", type=Path, help="Markdown 落盘路径")
    parser.add_argument("--out-json", type=Path, help="机读 JSON 落盘路径")
    return parser.parse_args(argv)


def _resolve_instruments(raw: str | None) -> tuple[str, ...]:
    """子集过滤；未知品种 → ``SnapshotValidationError``（不静默忽略）。"""
    known = available_instruments()
    if raw is None:
        return known
    chosen = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not chosen:
        raise SnapshotValidationError("watchlist.instruments", "--instruments 不能为空")
    unknown = [name for name in chosen if name not in known]
    if unknown:
        raise SnapshotValidationError(
            "watchlist.instruments", f"未知品种：{', '.join(unknown)}"
        )
    return chosen


def _validate(args: argparse.Namespace) -> str | None:
    if args.swing_bars < 1:
        return "--swing-bars 必须 ≥ 1"
    if args.workers < 1:
        return "--workers 必须 ≥ 1"
    return None


def _collect(
    names: Sequence[str],
    *,
    decide: Decider,
    swing: SwingHits,
    bars: int,
    workers: int,
) -> tuple[InstrumentRow, ...]:
    """按注册表顺序跑一遍（卡 9-36 阶段 D：``workers > 1`` 时并发抓取，输出顺序不变）。"""
    if workers <= 1 or len(names) <= 1:
        return tuple(
            build_row(name, decide=decide, swing=swing, bars=bars) for name in names
        )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return tuple(
            pool.map(
                lambda name: build_row(name, decide=decide, swing=swing, bars=bars),
                names,
            )
        )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    decide: Decider | None = None,
    swing: SwingHits | None = None,
    clock: Callable[[], datetime] = utc_now,
    env: Mapping[str, str] = os.environ,
) -> int:
    """遍历品种 → 组装 → 输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        names = _resolve_instruments(args.instruments)
    except SnapshotValidationError as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    now = clock()
    decider = decide or build_decider(
        api_key=env.get(COINGLASS_KEY_ENV) or None, transport=None, clock=clock
    )
    hits_fn: SwingHits = swing or (
        lambda asset_class, symbol, bars: default_swing(
            asset_class, symbol, bars, clock=clock
        )
    )
    rows = _collect(
        names, decide=decider, swing=hits_fn, bars=args.swing_bars, workers=args.workers
    )
    report = WatchlistReport(
        meta=ReportMeta(
            title=TITLE_TEMPLATE.format(day=now.date().isoformat()),
            generated_at=now.strftime(STAMP_FORMAT),
        ),
        rows=rows,
        notes=WATCHLIST_NOTES,
    )
    if args.out is not None:
        _write(args.out, render_markdown(report))
    elif args.out_json is None:
        sys.stdout.write(render_markdown(report) + "\n")
    if args.out_json is not None:
        _write(args.out_json, render_json(report))
    return EXIT_OK if any(row.error is None for row in rows) else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
