"""卡 6c：统合决策入口的组合根。

**职责边界（写死，防止它长成第二个引擎）**：
1. 只做装配与编排：取数 → 引擎 → 闸门 → 纸交易 → 记账；
2. 不含任何判定规则（阈值、方向、仓位一律在 `engine`/`services`）；
3. 不被 `engine`/`services`/`execution` 反向依赖（import-linter 强制）；
4. 不提供 `__main__`：入口只有 `structure_sentinel.api`。
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable

from structure_sentinel.engine.pipeline import run_pipeline
from structure_sentinel.execution import paper_trader, trade_log
from structure_sentinel.execution.risk_gate import evaluate_gate
from structure_sentinel.models.analysis import (
    DecisionView,
    capital_evidence,
    fragility_evidence,
)
from structure_sentinel.models.contracts import (
    EventWindow,
    GateContext,
    GateResult,
    TradePlan,
    TradeRecord,
    TradeState,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import state_store
from structure_sentinel.services.adapters import InstrumentAdapter, adapter_for
from structure_sentinel.services.decision import (
    build_engine_input,
    data_gaps,
    gap_layers,
)
from structure_sentinel.services.layer_notes import describe_layers
from structure_sentinel.services.sources import SourceMode
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpTransport

_LOGGER = logging.getLogger(__name__)

WHERE = "decision"
LIVE_REFUSED = "实盘需卡 4-10 二次批准；本卡只做纸交易"


@runtime_checkable
class _SourceNotes(Protocol):
    """可选能力（卡 9-46 D4）：适配器如实报出「本轮行情用了哪一级源」。

    为什么不加进 ``InstrumentAdapter`` 端口：端口只管引擎/执行层要的六个能力，
    「数据源审计备注」只有呈现需要的适配器（目前是商品）才有，硬塞进端口会逼
    其余适配器写一堆空实现。
    """

    def notes(self) -> tuple[str, ...]:
        """数据源备注（如 ``bars_source=push2his``）。"""
        ...


def _adapter_notes(adapter: object) -> tuple[str, ...]:
    """取适配器的数据源备注；没实现该能力的适配器 → 空（不改动它们）。"""
    if isinstance(adapter, _SourceNotes):
        return adapter.notes()
    return ()


@dataclass(frozen=True, slots=True)
class DecisionRequest:
    """一次决策请求的全部输入（集中传递，避免长参数列表）。"""

    snapshot_path: Path
    source: SourceMode = "file"
    instrument: str = "btc"
    api_key: str | None = None
    transport: HttpTransport | None = None
    clock: Callable[[], datetime] | None = None
    state_dir: Path | None = None
    record: bool = False


def run_decision(request: DecisionRequest) -> DecisionView:
    """取数 → 十层 → 闸门 →（可选）记账，返回可渲染的决策视图。

    卡 6d：``now`` 必须在**取数完成之后**再读——否则跨时段边界的取数会拿旧时间判新数据
    （金属 21:00 收盘场景），把本该 ``REJECT`` 的算成 ``APPROVE``。
    """
    adapter = adapter_for(
        request.instrument,
        api_key=request.api_key,
        transport=request.transport,
        clock=request.clock or utc_now,
    )
    engine_input = build_engine_input(
        snapshot_path=request.snapshot_path,
        source=request.source,
        instrument=request.instrument,
        api_key=request.api_key,
        transport=request.transport,
        clock=request.clock,
        state_dir=request.state_dir,
        adapter=adapter,  # 卡 9-57：取数与 notes 必须是同一个适配器实例
    )
    gaps = data_gaps(engine_input, asset_class=adapter.params.asset_class)
    state = _load_state(request.state_dir, request.instrument)
    now = (request.clock or utc_now)()
    plan = run_pipeline(engine_input, adapter.params, trade_state=state, now=now)
    gate = evaluate_gate(
        plan,
        GateContext(
            params=adapter.params,
            constraints=engine_input.constraints,
            session=adapter.session_state(now),
            live=False,
            blackout=_blackout(engine_input.events, now),
        ),
    )
    notes = (
        *_adapter_notes(adapter),
        *_record_if_needed(request, adapter, plan, gate, now),
    )
    executable = _effective_plan(plan, gate)
    return DecisionView(
        as_of=executable.timestamp,
        symbol=executable.symbol,
        decision=executable.decision,
        direction=executable.direction,
        no_trade_reason=executable.no_trade_reason,
        entry_price=executable.entry_price,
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
        fragility=fragility_evidence(engine_input.fragility),
        flow=capital_evidence(
            engine_input.capital, asset_class=adapter.params.asset_class
        ),
    )


def _effective_plan(plan: TradePlan, gate: GateResult) -> TradePlan:
    """闸门给出调整副本时以副本为准；``REJECT``（无副本）退回原计划，仅用于展示（卡 9-2）。"""
    return gate.adjusted_plan or plan


def decision_id(plan: TradePlan) -> str:
    """决策指纹：同一份快照重跑两次必须得到同一个 id（记账幂等的前提）。"""
    raw = "|".join(
        str(part)
        for part in (
            plan.symbol,
            plan.timestamp,
            plan.decision,
            plan.entry_price,
            plan.stop_loss,
            plan.take_profit,
            plan.position_size_pct,
        )
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _load_state(state_dir: Path | None, instrument: str) -> TradeState | None:
    """有状态目录才读状态：没有就不启用 L9 纪律层（而不是假装它通过了）。"""
    if state_dir is None:
        return None
    return state_store.load_state(state_store.state_path(state_dir, instrument))


def _blackout(events: tuple[EventWindow, ...], now: datetime) -> bool:
    """当前是否落在黑名单窗口内；时间不可解析时按"未命中"处理并告警。"""
    for event in events:
        start = _parse_time(event.starts_at)
        end = _parse_time(event.ends_at)
        if start is None or end is None:
            _LOGGER.warning("事件窗口时间不可解析，已跳过：%s", event)
            continue
        if start <= now <= end:
            return True
    return False


def _parse_time(value: str) -> datetime | None:
    """解析 ISO 时间；``Z`` 后缀由 Python 3.11+ 的 ``fromisoformat`` 原生支持。"""
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _record_if_needed(
    request: DecisionRequest,
    adapter: InstrumentAdapter,
    plan: TradePlan,
    gate: GateResult,
    now: datetime,
) -> tuple[str, ...]:
    """只有「显式要求 + 有计划 + 闸门放行」才落账；否则如实说明为什么没记。

    卡 9-2：记账/下单/指纹一律用**可执行计划**（``gate.adjusted_plan or plan``），
    否则闸门夹出来的仓位只停留在"建议"上、与实际成交不一致。
    """
    if not request.record:
        return ()
    executable = _effective_plan(plan, gate)
    if executable.decision != "TRADE":
        return ("未成交，无需记账",)
    if gate.status != "APPROVE":
        return (f"闸门未放行（{gate.status}），不记账",)
    if request.state_dir is None:
        raise SnapshotValidationError(f"{WHERE}.state_dir", "记录交易必须提供状态目录")
    return _write_record(request, adapter, executable, gate, now)


def _write_record(
    request: DecisionRequest,
    adapter: InstrumentAdapter,
    plan: TradePlan,
    gate: GateResult,
    now: datetime,
) -> tuple[str, ...]:
    state_dir = request.state_dir
    if state_dir is None:  # pragma: no cover - 调用方已拦截，这里只做类型收窄
        return ()
    path = state_store.state_path(state_dir, request.instrument)
    current = state_store.load_state(path)
    fingerprint = decision_id(plan)
    if current.last_decision_id == fingerprint:
        return ("已记账（重复）",)
    if _already_logged(state_dir, fingerprint):
        # 卡 6d：日志已写、状态未存（save_state 曾失败）→ 只补登状态，不再追加日志
        _mark_recorded(path, current, fingerprint, now)
        return ("已记账（补登）",)
    fill = paper_trader.execute(adapter.translate_order(plan))
    trade_log.append(
        state_dir,
        TradeRecord(
            recorded_at=now.isoformat(),
            symbol=plan.symbol,
            decision=plan.decision,
            direction=plan.direction,
            position_size_pct=plan.position_size_pct,
            gate_reason=gate.reason,
            fill_price=fill.price,
            decision_id=fingerprint,
            expected_price=fill.expected_price,
            slippage_bps=fill.slippage_bps,
        ),
    )
    _mark_recorded(path, current, fingerprint, now)
    return (f"已记账：成交价 {fill.price}",)


def _already_logged(state_dir: Path, fingerprint: str) -> bool:
    """日志里是否已有该决策（提交协议的自证点）。"""
    return any(
        record.decision_id == fingerprint for record in trade_log.load_all(state_dir)
    )


def _mark_recorded(
    path: Path, current: TradeState, fingerprint: str, now: datetime
) -> None:
    """记录一次已成交：计数 +1、写入指纹、更新时间。"""
    state_store.save_state(
        path,
        replace(
            current,
            trades_today=current.trades_today + 1,
            updated_at=now.isoformat(),
            last_decision_id=fingerprint,
        ),
    )


def render_text(view: DecisionView) -> str:
    """人读文本（字段顺序固定，便于 diff 与复盘对照）。"""
    # 缺数据必须标出「哪一层因此不生效」，否则用户看不出影响（卡 7-1 §4.4）
    gaps = "、".join(gap_layers(view.data_gaps)) if view.data_gaps else "（无）"
    lines = [
        f"Structure_Sentinel 决策  {view.symbol}  as_of={view.as_of}",
        f"结论      : {view.decision}"
        + (f"（{view.no_trade_reason}）" if view.no_trade_reason else ""),
        f"闸门      : {view.gate_status}（{view.gate_reason}）",
        f"置信度    : {view.confidence:.2f}",
        f"入场/止损/止盈: {view.entry_price} / {view.stop_loss} / {view.take_profit}",
        f"仓位/杠杆 : {view.position_size_pct} / {view.leverage}",
        f"缺数据    : {gaps}",
    ]
    if view.reasoning:
        lines.extend(
            f"逐层      : {note.line}"
            for note in describe_layers(
                dict(view.reasoning), early_exit=view.no_trade_reason
            )
        )
    lines.extend(f"备注      : {note}" for note in view.notes)
    lines.append(
        "说明      : 本结论仅为结构判定，不构成买卖建议；纸交易不触网、不下单。"
    )
    return "\n".join(lines)


def render_json(view: DecisionView) -> str:
    """机器读 JSON（dataclass 字段顺序固定 → 同输入两次调用字节相同）。"""
    return json.dumps(asdict(view), ensure_ascii=False, indent=2)
