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
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from structure_sentinel.app import DecisionRequest, run_decision
from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.analysis import (
    FlowEvidence,
    FragilityEvidence,
    InventoryEvidence,
    LiquidationEvidence,
    flow_evidence,
    fragility_evidence,
    inventory_evidence,
)
from structure_sentinel.models.contracts import (
    Bar,
    EventWindow,
    GateContext,
    MacroState,
    PriceBar,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FragilityInput, FundingFlowSnapshot
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.btc import CRYPTO_CONSTRAINTS, CryptoAdapter
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.daily_report import ReportMeta
from structure_sentinel.services.decision import CRYPTO_ASSET_CLASS
from structure_sentinel.services.expectancy import model_setup
from structure_sentinel.services.history import PAGE_LIMIT, FetchRequest, fetch_range
from structure_sentinel.services.liquidation_stats import (
    DEFAULT_DIR as LIQUIDATION_DIR,
)
from structure_sentinel.services.liquidation_stats import load_window
from structure_sentinel.services.sources.binance import HttpxJsonTransport
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.eastmoney_inventory import (
    EastmoneyInventoryClient,
    InventoryPoint,
    resolve_product,
)
from structure_sentinel.services.sources.http import HttpTransport, HttpxTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient
from structure_sentinel.services.sources.sina_us import SinaUsClient
from structure_sentinel.services.swing_setups import evaluate_swing_setups
from structure_sentinel.services.universe import DEFAULT_UNIVERSE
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
# 卡 9-66：库存/仓单回溯窗口（日频，取最近 N 日用来算 `days` 与取最后一日）
INVENTORY_LOOKBACK_DAYS = 30
SWING_BUFFER = 5
CRYPTO_BUFFER = 5
TIMEOUT_S = 30.0
MS_PER_DAY = 86_400_000
MS_PER_HOUR = 3_600_000
# 代理口径下的缺口**全部**按取数结果动态记（卡 9-41 先改 capital/fragility；卡 9-49 把 macro/events 也接上 FRED）
PROXY_NOTE_L3: str = "l3=volume_profile(proxy)"
PROXY_NOTE_L0: str = "l0=fred"
PROXY_NOTE_L0_MISSING: str = "macro(L0 未生效)"
PROXY_NOTE_L10: str = "l10=fred+opex"
PROXY_NOTE_L10_MISSING: str = "events(L10 未生效)"
PROXY_NOTE_CAPITAL: str = "capital=binance_futures"
PROXY_NOTE_CAPITAL_MISSING: str = "capital(L4 未生效)"
PROXY_NOTE_KEY: str = "无 COINGLASS_API_KEY → Binance 代理口径"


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
    # 卡 9-59：`flow` 只有币圈（funding 四项）、`fragility` 全资产类（L3.6 分位）
    flow: FlowEvidence | None = None
    fragility: FragilityEvidence | None = None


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
        fragility=view.fragility,
        flow=view.flow,
    )


def _crypto_adapter(instrument: str) -> CryptoAdapter | None:
    """取加密适配器（非加密品种 → ``None``；代理口径只走加密）。"""
    adapter = adapter_for(instrument)
    return adapter if isinstance(adapter, CryptoAdapter) else None


def proxy_funding(instrument: str) -> FundingFlowSnapshot | None:
    """代理口径的免费资金面（卡 9-41）：`CryptoAdapter.free_funding()`（7-2 的 Binance 合约端点）；失败 → None。"""
    adapter = _crypto_adapter(instrument)
    return None if adapter is None else adapter.free_funding()


def proxy_fragility(
    instrument: str, bars: tuple[PriceBar, ...]
) -> FragilityInput | None:
    """代理口径的 L3.6 输入（卡 9-41）：由 bars 派生（7-4 / 9-8）；全缺 → None。"""
    adapter = _crypto_adapter(instrument)
    return None if adapter is None else adapter.fragility_from(bars)


def local_liquidations(
    symbol: str, *, now: datetime, directory: Path = LIQUIDATION_DIR
) -> LiquidationEvidence | None:
    """卡 9-61：本地清算流窗口统计（9-54 落盘；**采样**；无文件 → None，不造 0）。"""
    try:
        return load_window(directory, symbol=symbol, now=now)
    except (OSError, ValueError) as exc:
        LOGGER.warning("清算流聚合失败（%s）：%s", symbol, exc)
        return None


def proxy_macro(instrument: str) -> MacroState | None:
    """代理口径的 L0 宏观（卡 9-49）：``CryptoAdapter.macro_state()``（FRED 三序列）；取不到 → None。"""
    adapter = _crypto_adapter(instrument)
    return None if adapter is None else adapter.macro_state()


def proxy_events(instrument: str) -> tuple[EventWindow, ...]:
    """代理口径的 L10 事件日历（卡 9-49）：FRED 发布日程 + OPEX；取不到 → 空元组。"""
    adapter = _crypto_adapter(instrument)
    return () if adapter is None else adapter.event_windows()


def _proxy_gaps(
    funding: FundingFlowSnapshot | None,
    fragility: FragilityInput | None,
    macro: MacroState | None,
    events: tuple[EventWindow, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """代理口径的动态 ``data_gaps`` / ``notes``（9-41 D1/D4 + 9-49）：取到就不记缺、文案如实。"""
    gaps: list[str] = []
    notes = [PROXY_NOTE_L3]
    if macro is None:
        gaps.append("macro")
        notes.append(PROXY_NOTE_L0_MISSING)
    else:
        notes.append(PROXY_NOTE_L0)
    if not events:
        gaps.append("events")
        notes.append(PROXY_NOTE_L10_MISSING)
    else:
        notes.append(PROXY_NOTE_L10)
    if funding is None:
        gaps.append("capital")
        notes.append(PROXY_NOTE_CAPITAL_MISSING)
    else:
        notes.append(PROXY_NOTE_CAPITAL)
    if fragility is None:
        gaps.append("fragility")
    notes.append(PROXY_NOTE_KEY)
    return tuple(gaps), tuple(notes)


def decide_crypto_proxy(  # noqa: PLR0913  # reason: 公开入口，5 个可选注入点（测试打桩）+ 时钟
    instrument: str,
    *,
    clock: Callable[[], datetime],
    funding_fn: Callable[[str], FundingFlowSnapshot | None] = proxy_funding,
    fragility_fn: Callable[
        [str, tuple[PriceBar, ...]], FragilityInput | None
    ] = proxy_fragility,
    macro_fn: Callable[[str], MacroState | None] = proxy_macro,
    events_fn: Callable[[str], tuple[EventWindow, ...]] = proxy_events,
) -> DecisionOutcome:
    """加密无 key 回退（D4 + 卡 9-41 + 9-49）：Binance 1h 已收盘 K → volume_profile 代理
    + 免费资金面/L3.6 + FRED 宏观/事件日历 → 闸门。"""
    try:
        adapter = adapter_for(instrument)
        now = clock()
        series = _crypto_hourly(adapter.params.symbol, now)
        inputs = build_engine_inputs(series, zones_from_bars=True)
        base = replace(inputs[-1], constraints=CRYPTO_CONSTRAINTS)
        funding = funding_fn(instrument)
        fragility = fragility_fn(instrument, base.bars)
        macro = macro_fn(instrument)
        events = events_fn(instrument)
        market = (
            base.market if funding is None else replace(base.market, funding=funding)
        )
        engine_input = replace(
            base, market=market, fragility=fragility, macro=macro, events=events
        )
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
    gaps, notes = _proxy_gaps(funding, fragility, macro, events)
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
        data_gaps=gaps,
        notes=notes,
        reasoning=tuple(executable.reasoning.items()),
        flow=flow_evidence(funding),
        fragility=fragility_evidence(fragility),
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


class _InventoryPort(Protocol):
    """库存取数端口（9-25 东财客户端满足；单测用假客户端）。"""

    def fetch_inventory(
        self, product: str, *, since: str
    ) -> tuple[InventoryPoint, ...]: ...


def local_inventory(
    symbol: str,
    *,
    now: datetime,
    client: _InventoryPort,
    codes: Mapping[str, str],
) -> InventoryEvidence | None:
    """卡 9-66：最近一个交易日的仓单 / 库存（9-25 东财源）；缺 / 失败 → None + warning。"""
    since = (now - timedelta(days=INVENTORY_LOOKBACK_DAYS)).date().isoformat()
    try:
        code = resolve_product(codes, symbol)
        points = client.fetch_inventory(code, since=since)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("库存/仓单不可用（%s）：%s", symbol, exc)
        return None
    if not points:
        return None
    last = points[-1]
    return inventory_evidence(
        date=last.date,
        warrant=last.warrant,
        change=last.change,
        days=len(points),
    )


def build_inventory_sink(*, now: datetime) -> Callable[[str], InventoryEvidence | None]:
    """卡 9-66：造库存取数 sink（品种码表一轮取 1 次；每品种再来 1 次库存请求）。"""
    client = EastmoneyInventoryClient(HttpxTransport(timeout_s=TIMEOUT_S))
    try:
        codes = client.fetch_product_codes()
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("库存品种码表不可用，本轮库存留空：%s", exc)
        return lambda symbol: None
    return lambda symbol: local_inventory(symbol, now=now, client=client, codes=codes)


def build_row(  # noqa: PLR0913  # reason: 组装入口逐项注入（判定/波段/回看根数/L4 证据），测试逐项替身
    instrument: str,
    *,
    decide: Decider,
    swing: SwingHits,
    bars: int,
    liquidations: LiquidationEvidence | None = None,
    inventory: InventoryEvidence | None = None,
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
        flow=outcome.flow,
        fragility=outcome.fragility,
        liquidations=liquidations,
        inventory=inventory,
    )


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="全品种十层日报 v2（注册表逐品种：十层 + 闸门 + 波段）"
    )
    parser.add_argument(
        "--instruments",
        help=f"逗号分隔的品种子集（缺省 = 默认范围 {len(DEFAULT_UNIVERSE)} 个：卡 9-50）",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_instruments",
        help=f"跑注册表全部 {len(available_instruments())} 个（默认只跑 {len(DEFAULT_UNIVERSE)} 个）",
    )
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


def _resolve_instruments(
    raw: str | None, *, all_instruments: bool = False
) -> tuple[str, ...]:
    """子集过滤；未知品种 → ``SnapshotValidationError``（不静默忽略）。

    缺省 = ``DEFAULT_UNIVERSE``（卡 9-50：池 + 金属 52 个）；``--all`` 才跑注册表全集 90。
    """
    known = available_instruments()
    if raw is None:
        return known if all_instruments else DEFAULT_UNIVERSE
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


def _collect(  # noqa: PLR0913  # reason: 并发/单线程两路径共用同一组依赖注入参数（测试逐项替身）
    names: Sequence[str],
    *,
    decide: Decider,
    swing: SwingHits,
    bars: int,
    workers: int,
    liquidations: Callable[[str], LiquidationEvidence | None] | None = None,
    inventory: Callable[[str], InventoryEvidence | None] | None = None,
) -> tuple[InstrumentRow, ...]:
    """按注册表顺序跑一遍（卡 9-36 阶段 D：``workers > 1`` 时并发抓取，输出顺序不变）。"""
    sink: Callable[[str], LiquidationEvidence | None] = (
        (lambda name: None) if liquidations is None else liquidations
    )
    stock: Callable[[str], InventoryEvidence | None] = (
        (lambda name: None) if inventory is None else inventory
    )

    def _row(name: str) -> InstrumentRow:
        """按品种代码（`params.symbol`）喂 L4 / 库存取数（不是品种名）；库存只给商品行（卡 9-66 D2）。"""
        params = get_params(name)
        return build_row(
            name,
            decide=decide,
            swing=swing,
            bars=bars,
            liquidations=sink(params.symbol),
            inventory=stock(params.symbol)
            if params.asset_class == ASSET_CLASS_COMMODITY
            else None,
        )

    if workers <= 1 or len(names) <= 1:
        return tuple(_row(name) for name in names)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return tuple(pool.map(_row, names))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main(  # noqa: PLR0913  # reason: 入口：可注入 decide/swing/clock/env/liquidations（测试逐项替身）
    argv: Sequence[str] | None = None,
    *,
    decide: Decider | None = None,
    swing: SwingHits | None = None,
    clock: Callable[[], datetime] = utc_now,
    env: Mapping[str, str] = os.environ,
    liquidations: Callable[[str], LiquidationEvidence | None] | None = None,
    inventory: Callable[[str], InventoryEvidence | None] | None = None,
) -> int:
    """遍历品种 → 组装 → 输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        names = _resolve_instruments(
            args.instruments, all_instruments=args.all_instruments
        )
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
        names,
        decide=decider,
        swing=hits_fn,
        bars=args.swing_bars,
        workers=args.workers,
        liquidations=liquidations
        or (lambda symbol: local_liquidations(symbol, now=now)),
        inventory=inventory or build_inventory_sink(now=now),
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
