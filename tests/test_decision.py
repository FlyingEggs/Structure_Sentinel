"""卡 6c：统一决策入口的契约测试（组合根 + 引擎输入翻译 + 记账幂等）。"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.api.cli import EXIT_INPUT_ERROR, EXIT_OK, main
from structure_sentinel.app import decision as app_decision
from structure_sentinel.app.decision import (
    DecisionRequest,
    _blackout,
    _load_state,
    _parse_time,
    _record_if_needed,
    _write_record,
    decision_id,
    render_json,
    render_text,
    run_decision,
)
from structure_sentinel.execution import paper_trader, trade_log
from structure_sentinel.models.analysis import (
    DecisionView,
    FlowEvidence,
    capital_evidence,
)
from structure_sentinel.models.contracts import (
    CapitalFlow,
    DataQuality,
    EngineInput,
    EventWindow,
    FragilityInput,
    GateContext,
    GateResult,
    GateStatus,
    MacroState,
    MarketSnapshot,
    OrderInstruction,
    PortfolioContext,
    PortfolioParams,
    PortfolioState,
    SessionState,
    TradePlan,
    TradeRecord,
    TradeState,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import state_store
from structure_sentinel.services.adapters import adapter_for, get_params
from structure_sentinel.services.adapters.btc import CRYPTO_CONSTRAINTS
from structure_sentinel.services.decision import (
    _value_of,
    build_engine_input,
    data_gaps,
    gap_layers,
)
from structure_sentinel.services.pipeline import collect_snapshot
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import SourceMode
from structure_sentinel.services.sources.coinglass import utc_now

FIXED_NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)
START_ISO = "2025-12-10T20:00:00+00:00"
END_ISO = "2025-12-10T20:30:00+00:00"
APPROVED = GateResult(status="APPROVE", reason="APPROVED", adjusted_plan=None)
LIVE_PRICE = 111.0
ENTRY = 48_400.0
STOP = 49_500.0
TAKE_PROFIT = 46_000.0
SIZE = 0.03
ADJUSTED_SIZE = 0.01
LEVERAGE = 2.0
CONFIDENCE = 0.42


class _StubAdapter:
    """只读桩适配器：不触网，用于验证组合根逐字段透传。"""

    params = get_params("btc")

    def fetch_engine_input(self) -> EngineInput:
        raise AssertionError("桩适配器不提供 live 数据")

    def session_state(self, now: datetime) -> SessionState:
        return SessionState(is_open=True, label="STUB")

    def event_windows(self) -> tuple[EventWindow, ...]:
        return ()

    def anchor_symbols(self) -> tuple[str, ...]:
        return ()

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        return OrderInstruction(
            symbol=plan.symbol,
            side=plan.direction,
            quantity=2.0,
            price=plan.entry_price or 0.0,
            order_type="LIMIT",
            contract_month=None,
        )


class _NotesAdapter(_StubAdapter):
    """带数据源备注的桩适配器（卡 9-46：目前只有商品适配器实现这个可选能力）。"""

    def notes(self) -> tuple[str, ...]:
        return ("bars_source=push2his",)


class _StubTransport:
    """传输替身：只用于验证「注入是否原样透传」（真发请求就报错）。"""

    def get_json(self, url: str, *, params: Any, headers: Any) -> Any:
        raise AssertionError("测试不应发起真实请求")


class _LiveAdapter(_StubAdapter):
    """live 桩：返回与快照同源的引擎输入，触发 ``build_engine_input`` 的 live 分支。"""

    def __init__(self, snapshot_path: Path) -> None:
        self._snapshot_path = snapshot_path

    def fetch_engine_input(self) -> EngineInput:
        return EngineInput(
            market=load_snapshot(self._snapshot_path),
            constraints=CRYPTO_CONSTRAINTS,
        )


class _StockLiveAdapter(_StubAdapter):
    """非加密（US_STOCK）live 桩：返回带标记的 EngineInput，与任何基准快照无关。"""

    params = get_params("nvda")

    def __init__(self) -> None:
        self.result = EngineInput(
            market=MarketSnapshot(as_of="live-as-of", price=135.79),
            capital=CapitalFlow(etf_flow=None, put_call_ratio=0.6095),
        )

    def fetch_engine_input(self) -> EngineInput:
        return self.result


def test_data_gaps_lists_every_missing_input(sample_snapshot_path: Path) -> None:
    """file 模式只填 market/constraints/quality：其余四项如实上报。

    卡 7-2：加密的 L4 输入是 ``market.funding``，而样本快照自带 funding，
    所以 ``capital`` **不再**算缺口（L4 有数据）。真正的 L4 缺口见
    ``test_crypto_capital_gap_follows_market_funding``。
    """
    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="file", instrument="btc"
    )

    assert data_gaps(engine_input) == ("macro", "state", "bars", "events", "fragility")


def test_file_mode_fills_exactly_three_fields(sample_snapshot_path: Path) -> None:
    """file 模式逐字段钉死：数据字段不许悄悄多填（填了就等于伪造数据）。

    卡 8-19：`portfolio` 不是数据而是「参数（data/portfolio.json）+ 可选状态」，
    从本卡起 file 模式也注入默认 `PortfolioContext`（params=默认、state=空态）。
    """
    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="file", instrument="btc"
    )

    assert engine_input.market == load_snapshot(sample_snapshot_path)
    assert engine_input.constraints == CRYPTO_CONSTRAINTS
    assert engine_input.quality == DataQuality(sources=("snapshot",))
    assert engine_input.macro is None
    assert engine_input.state is None
    assert engine_input.bars == ()
    assert engine_input.events == ()
    assert engine_input.capital is None
    assert engine_input.portfolio == PortfolioContext(
        params=PortfolioParams(), state=PortfolioState()
    )
    assert engine_input.fragility is None


def test_live_mode_passes_every_field_through(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """live 模式必须把适配器的每个字段原样传下去（含 market 合并）。"""
    live_market = load_snapshot(sample_snapshot_path)
    stub_input = EngineInput(
        market=replace(live_market, price=LIVE_PRICE),
        macro=object(),  # type: ignore[arg-type]  # reason: 只验证透传，不校验类型
        state="STATE",  # type: ignore[arg-type]  # reason: 同上
        constraints=CRYPTO_CONSTRAINTS,
        quality=DataQuality(sources=("gex", "etf_flow"), completeness=0.5),
        bars=("BAR",),  # type: ignore[arg-type]  # reason: 同上
        events=(EventWindow("CPI", "2025-12-10T20:00:00Z", "2025-12-10T21:00:00Z"),),
        capital="CAPITAL",  # type: ignore[arg-type]  # reason: 同上
        portfolio="PORTFOLIO",  # type: ignore[arg-type]  # reason: 同上
        fragility="FRAGILITY",  # type: ignore[arg-type]  # reason: 只验证透传
    )

    class _Adapter:
        params = get_params("btc")

        def fetch_engine_input(self) -> EngineInput:
            return stub_input

    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for", lambda *a, **k: _Adapter()
    )

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="live", instrument="btc"
    )

    assert engine_input.market.price == LIVE_PRICE
    assert engine_input.macro is stub_input.macro
    assert engine_input.state == "STATE"
    assert engine_input.bars == ("BAR",)
    assert engine_input.events == stub_input.events
    assert engine_input.capital == "CAPITAL"
    assert engine_input.portfolio == "PORTFOLIO"
    assert engine_input.fragility == "FRAGILITY"
    assert engine_input.quality == stub_input.quality
    assert engine_input.constraints == CRYPTO_CONSTRAINTS


def test_build_engine_input_reuses_injected_adapter(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 9-57：传 `adapter` 就直接用它取数，不再新建另一个同品种适配器。

    为什么关键：`notes()`（数据源标注）挂在**取数用的那个实例**上 ——
    两次 `adapter_for` 会让「本轮用了哪个源」永远报不出来。
    """
    live = _StockLiveAdapter()

    def _boom(*args: object, **kwargs: object) -> object:
        raise AssertionError("传了 adapter 就不该再调 adapter_for")

    monkeypatch.setattr("structure_sentinel.services.decision.adapter_for", _boom)

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path,
        source="live",
        instrument="nvda",
        adapter=live,
    )

    assert engine_input.market.price == live.result.market.price
    assert engine_input.capital == live.result.capital


def _distinct_plan(make_trade_plan: Any) -> TradePlan:
    """每个字段取互不相同的值：字段互换的变异体才杀得掉。"""
    plan: TradePlan = make_trade_plan(
        symbol="BTCUSDT",
        timestamp="2025-12-10T20:30:00Z",
        direction="SHORT",
        decision="TRADE",
        no_trade_reason=None,
        confidence=CONFIDENCE,
        entry_price=ENTRY,
        stop_loss=STOP,
        take_profit=TAKE_PROFIT,
        position_size_pct=SIZE,
        leverage=LEVERAGE,
    )
    return plan


def test_run_decision_maps_every_field(
    sample_snapshot_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """组合根必须逐字段透传：任何"取错属性"都必须被抓到。"""
    plan = _distinct_plan(make_trade_plan)
    gate = GateResult(status="NEED_CONFIRM", reason="NEED_HUMAN", adjusted_plan=None)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.as_of == plan.timestamp
    assert view.symbol == plan.symbol
    assert view.decision == "TRADE"
    assert view.direction == "SHORT"
    assert view.no_trade_reason is None
    assert view.entry_price == ENTRY
    assert view.stop_loss == STOP
    assert view.take_profit == TAKE_PROFIT
    assert view.position_size_pct == SIZE
    assert view.leverage == LEVERAGE
    assert view.confidence == CONFIDENCE
    assert view.gate_status == "NEED_CONFIRM"
    assert view.gate_reason == "NEED_HUMAN"
    assert view.notes == ()


def test_run_decision_exposes_capital_flow_evidence(
    sample_snapshot_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 9-60：`DecisionView.flow` 带出非加密 L4（capital）+ missing；未提供的字段不填 0。"""
    plan = _distinct_plan(make_trade_plan)
    gate = GateResult(status="APPROVE", reason="OK", adjusted_plan=None)
    real_build = app_decision.build_engine_input
    monkeypatch.setattr(
        app_decision,
        "build_engine_input",
        lambda **kwargs: replace(
            real_build(**kwargs),
            capital=CapitalFlow(etf_flow=1_000_000.0, put_call_ratio=0.61),
        ),
    )
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.flow == FlowEvidence(
        etf_flow=1_000_000.0,
        put_call_ratio=0.61,
        missing=("gex_flip_level",),
    )


def test_capital_evidence_returns_none_without_capital() -> None:
    """`None` 与全默认 `CapitalFlow()` 都是「没提供」→ `None`（不造结论）。"""
    assert capital_evidence(None) is None
    assert capital_evidence(CapitalFlow()) is None


def test_capital_evidence_lists_missing_and_present_fields() -> None:
    """有货的填、缺的列进 `missing`（不填 0）。"""
    evidence = capital_evidence(CapitalFlow(etf_flow=2_000_000.0, gex_flip_level=181.5))

    assert evidence == FlowEvidence(
        etf_flow=2_000_000.0,
        gex_flip_level=181.5,
        missing=("put_call_ratio",),
    )


SEAT_NET_LONG_CHANGE = -6917.0
CFTC_NET_LONG = 169813.0
ETF_GOLD_FLOW = -513287988.0


def test_capital_evidence_commodity_expected_fields() -> None:
    """卡 9-63：商品行 `missing` 只列商品六项里真缺的（不再报美股的 `etf_flow`）。"""
    evidence = capital_evidence(
        CapitalFlow(
            seat_net_long_change=SEAT_NET_LONG_CHANGE, seat_consensus="BEARISH"
        ),
        asset_class="COMMODITY",
    )

    assert evidence is not None
    assert evidence.seat_net_long_change == SEAT_NET_LONG_CHANGE
    assert evidence.seat_consensus == "BEARISH"
    assert evidence.missing == (
        "roll_yield",
        "term_structure",
        "net_buy_ratio",
        "volume_change_pct",
    )
    assert evidence.etf_flow is None
    assert evidence.cftc_net_long is None


def test_capital_evidence_metal_expected_fields() -> None:
    """卡 9-63：金属行按四项（CFTC / ETF 黄金流向 / 主动买盘 / 放量）算 missing。"""
    evidence = capital_evidence(
        CapitalFlow(cftc_net_long=CFTC_NET_LONG, etf_gold_flow=ETF_GOLD_FLOW),
        asset_class="METAL",
    )

    assert evidence is not None
    assert evidence.cftc_net_long == CFTC_NET_LONG
    assert evidence.etf_gold_flow == ETF_GOLD_FLOW
    assert evidence.missing == ("net_buy_ratio", "volume_change_pct")


def test_capital_evidence_unknown_asset_class_falls_back_to_stock_fields() -> None:
    """资产类未知 / 省略 → 9-60 的三项口径（向后兼容）。"""
    evidence = capital_evidence(CapitalFlow(put_call_ratio=0.61))

    assert evidence is not None
    assert evidence.missing == ("etf_flow", "gex_flip_level")


def test_run_decision_merges_adapter_source_notes(
    sample_snapshot_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 9-46 D4：适配器的 `notes()`（数据源标注）并入决策视图备注，报告行才看得见来源。"""
    plan = _distinct_plan(make_trade_plan)
    gate = GateResult(status="NEED_CONFIRM", reason="NEED_HUMAN", adjusted_plan=None)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _NotesAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.notes == ("bars_source=push2his",)


def test_run_decision_uses_adjusted_plan(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 9-2：闸门给出调整副本时，视图数值必须用副本（否则展示与记账两张皮）。"""
    plan = _distinct_plan(make_trade_plan)
    adjusted = replace(
        plan,
        position_size_pct=ADJUSTED_SIZE,
        leverage=1.0,
        reasoning={"layer_0_trend": "DOWN"},
    )
    gate = GateResult(status="APPROVE", reason="RISK_CAPPED", adjusted_plan=adjusted)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.position_size_pct == ADJUSTED_SIZE
    assert view.leverage == 1.0
    assert view.entry_price == ENTRY
    assert view.stop_loss == STOP
    assert view.gate_status == "APPROVE"
    assert view.gate_reason == "RISK_CAPPED"
    # 卡 9-27：逐层留痕也必须来自「可执行计划」（调整副本），不是原始计划
    assert view.reasoning == (("layer_0_trend", "DOWN"),)


def test_run_decision_carries_layer_reasoning(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 9-27：引擎的 ``TradePlan.reasoning`` 原样进视图（有序对），供邮件逐层渲染。"""
    plan = replace(
        _distinct_plan(make_trade_plan),
        reasoning={"layer_0_trend": "UP", "layer_5_odds": "1.842"},
    )
    gate = GateResult(status="APPROVE", reason="APPROVED", adjusted_plan=None)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.reasoning == (("layer_0_trend", "UP"), ("layer_5_odds", "1.842"))


def test_run_decision_reject_keeps_raw_plan_for_display(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``REJECT``（无调整副本）时退回原计划，仅供展示：数字仍在、闸门明示拒绝。"""
    plan = _distinct_plan(make_trade_plan)
    gate = GateResult(
        status="REJECT", reason="OUTSIDE_TRADING_HOURS", adjusted_plan=None
    )
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.gate_status == "REJECT"
    assert view.position_size_pct == SIZE
    assert view.leverage == LEVERAGE


def test_record_if_needed_uses_adjusted_plan(
    tmp_path: Path, make_trade_plan: Any
) -> None:
    """``_record_if_needed`` 直接调用时同样以调整副本落账（指纹/仓位都是副本的）。"""
    plan = _distinct_plan(make_trade_plan)
    adjusted = replace(plan, position_size_pct=ADJUSTED_SIZE, leverage=1.0)
    gate = GateResult(status="APPROVE", reason="RISK_CAPPED", adjusted_plan=adjusted)

    notes = _record_if_needed(
        DecisionRequest(
            snapshot_path=Path("unused.json"), state_dir=tmp_path, record=True
        ),
        _StubAdapter(),
        plan,
        gate,
        FIXED_NOW,
    )

    assert notes[0].startswith("已记账：成交价")
    records = trade_log.load_all(tmp_path)
    assert [item.position_size_pct for item in records] == [ADJUSTED_SIZE]
    assert [item.decision_id for item in records] == [decision_id(adjusted)]
    assert records[0].gate_reason == "RISK_CAPPED"


def test_run_decision_records_adjusted_plan(
    tmp_path: Path,
    sample_snapshot_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """端到端：记账与状态文件都必须提交「可执行计划」的指纹与仓位（卡 9-2）。"""
    plan = _distinct_plan(make_trade_plan)
    adjusted = replace(plan, position_size_pct=ADJUSTED_SIZE, leverage=1.0)
    gate = GateResult(status="APPROVE", reason="RISK_CAPPED", adjusted_plan=adjusted)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: gate)
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())

    view = run_decision(
        DecisionRequest(
            snapshot_path=sample_snapshot_path,
            state_dir=tmp_path,
            record=True,
            clock=lambda: FIXED_NOW,
        )
    )

    assert view.notes[0].startswith("已记账：成交价")
    record = trade_log.load_all(tmp_path)[0]
    assert record.position_size_pct == ADJUSTED_SIZE
    assert record.decision_id == decision_id(adjusted)
    state = json.loads((tmp_path / "btc.json").read_text(encoding="utf-8"))
    assert state["last_decision_id"] == decision_id(adjusted)


def test_run_decision_uses_loaded_state(
    sample_snapshot_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """给了 state_dir 就必须把状态喂给引擎（否则 L9 永远不会生效）。"""
    seen: dict[str, object] = {}

    def _capture(engine_input: object, params: object, **kwargs: object) -> TradePlan:
        seen["trade_state"] = kwargs.get("trade_state")
        seen["now"] = kwargs.get("now")
        raise RuntimeError("stop-here")

    monkeypatch.setattr(app_decision, "run_pipeline", _capture)
    (tmp_path / "btc.json").write_text(
        '{"trades_today": 2, "consecutive_losses": 1, '
        '"cooldown_until": null, "updated_at": null}',
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        run_decision(
            DecisionRequest(
                snapshot_path=sample_snapshot_path,
                state_dir=tmp_path,
                clock=lambda: FIXED_NOW,
            )
        )

    assert seen["trade_state"] == TradeState(trades_today=2, consecutive_losses=1)
    assert seen["now"] == FIXED_NOW


def test_load_state_without_dir_returns_none() -> None:
    """没有状态目录就不启用 L9（返回 None，而不是空态冒充"今天没交易"）。"""
    assert _load_state(None, "btc") is None


def test_run_decision_forwards_request_to_dependencies(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """请求里的每个字段都必须原样交给 adapter_for / build_engine_input（不许丢、不许改成 None）。"""
    plan = _distinct_plan(make_trade_plan)
    adapter_calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
    builder_calls: list[dict[str, object]] = []
    created: list[_StubAdapter] = []
    transport = _StubTransport()

    def _clock() -> datetime:
        return FIXED_NOW

    def _adapter_for(*args: object, **kwargs: object) -> _StubAdapter:
        adapter_calls.append((args, kwargs))
        adapter = _StubAdapter()
        created.append(adapter)
        return adapter

    def _builder(**kwargs: object) -> EngineInput:
        builder_calls.append(dict(kwargs))
        return EngineInput(
            market=load_snapshot(sample_snapshot_path),
            constraints=CRYPTO_CONSTRAINTS,
        )

    monkeypatch.setattr(app_decision, "adapter_for", _adapter_for)
    monkeypatch.setattr(app_decision, "build_engine_input", _builder)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: APPROVED)

    run_decision(
        DecisionRequest(
            snapshot_path=sample_snapshot_path,
            source="live",
            instrument="btc",
            api_key="KEY",
            transport=transport,
            clock=_clock,
        )
    )

    assert adapter_calls == [
        (("btc",), {"api_key": "KEY", "transport": transport, "clock": _clock})
    ]
    assert builder_calls == [
        {
            "snapshot_path": sample_snapshot_path,
            "source": "live",
            "instrument": "btc",
            "api_key": "KEY",
            "transport": transport,
            "clock": _clock,
            "state_dir": None,
            # 卡 9-57：取数与 notes 必须同一个实例（否则 bars_source 永远报不出来）
            "adapter": created[0],
        }
    ]


def test_run_decision_builds_gate_context(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """闸门上下文逐字段钉死：session 用取数后的时间、黑名单按事件窗口算、live 恒 False。"""
    plan = _distinct_plan(make_trade_plan)
    engine_input = EngineInput(
        market=load_snapshot(sample_snapshot_path),
        constraints=CRYPTO_CONSTRAINTS,
        events=(EventWindow("CPI", START_ISO, "2025-12-10T21:00:00Z"),),
    )
    captured: dict[str, Any] = {}
    session_nows: list[datetime] = []

    class _Adapter(_StubAdapter):
        def session_state(self, now: datetime) -> SessionState:
            session_nows.append(now)
            return SessionState(is_open=True, label=f"AT-{now.isoformat()}")

    def _spy_context(**kwargs: Any) -> GateContext:
        captured.update(kwargs)
        return GateContext(**kwargs)

    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _Adapter())
    monkeypatch.setattr(app_decision, "build_engine_input", lambda **k: engine_input)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: APPROVED)
    monkeypatch.setattr(app_decision, "GateContext", _spy_context)

    run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert session_nows == [FIXED_NOW]
    assert captured == {
        "params": get_params("btc"),
        "constraints": CRYPTO_CONSTRAINTS,
        "session": SessionState(is_open=True, label=f"AT-{FIXED_NOW.isoformat()}"),
        "live": False,
        "blackout": True,
    }


def test_run_decision_uses_adapter_asset_class_for_gaps(
    sample_snapshot_path: Path, make_trade_plan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """非加密品种的 L4 缺口看 ``EngineInput.capital``：按加密口径看 funding 会漏报。"""

    class _StockAdapter(_StubAdapter):
        params = get_params("nvda")

    engine_input = EngineInput(
        market=load_snapshot(sample_snapshot_path),
        constraints=CRYPTO_CONSTRAINTS,
    )
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StockAdapter())
    monkeypatch.setattr(app_decision, "build_engine_input", lambda **k: engine_input)
    monkeypatch.setattr(
        app_decision, "run_pipeline", lambda *a, **k: _distinct_plan(make_trade_plan)
    )
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: APPROVED)

    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert "capital" in view.data_gaps


def test_run_decision_records_trade_with_exact_payload(
    tmp_path: Path,
    sample_snapshot_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """端到端记账：落盘记录的每个字段、状态计数与更新时间都必须精确（不许写成 None）。"""
    plan = _distinct_plan(make_trade_plan)
    fingerprint = decision_id(plan)
    adapter = adapter_for("btc")
    engine_input = EngineInput(
        market=load_snapshot(sample_snapshot_path),
        constraints=CRYPTO_CONSTRAINTS,
    )
    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: adapter)
    monkeypatch.setattr(app_decision, "build_engine_input", lambda **k: engine_input)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: APPROVED)

    view = run_decision(
        DecisionRequest(
            snapshot_path=sample_snapshot_path,
            state_dir=tmp_path,
            record=True,
            clock=lambda: FIXED_NOW,
        )
    )

    fill = paper_trader.execute(adapter.translate_order(plan))
    assert view.notes == (f"已记账：成交价 {fill.price}",)
    assert trade_log.load_all(tmp_path) == (
        TradeRecord(
            recorded_at=FIXED_NOW.isoformat(),
            symbol="BTCUSDT",
            decision="TRADE",
            direction="SHORT",
            position_size_pct=SIZE,
            gate_reason="APPROVED",
            fill_price=fill.price,
            decision_id=fingerprint,
            expected_price=fill.expected_price,
            slippage_bps=fill.slippage_bps,
        ),
    )
    assert json.loads((tmp_path / "btc.json").read_text(encoding="utf-8")) == {
        "trades_today": 1,
        "consecutive_losses": 0,
        "cooldown_until": None,
        "updated_at": FIXED_NOW.isoformat(),
        "last_decision_id": fingerprint,
    }


@pytest.mark.parametrize(
    ("value", "provided"),
    [
        ("2025-12-10T20:30:00Z", True),
        ("2025-12-10T20:30:00+00:00", True),
        ("", False),
        ("not-a-time", False),
    ],
)
def test_parse_time(value: str, provided: bool) -> None:
    """Z 后缀必须能解析；不可解析返回 None（由调用方按未命中处理）。"""
    parsed = _parse_time(value)

    assert (parsed is not None) is provided


@pytest.mark.parametrize(
    ("field", "value", "missing"),
    [
        ("bars", (), True),
        ("bars", ("BAR",), False),
        ("macro", None, True),
        ("capital", "CAPITAL", False),
    ],
)
def test_value_of_treats_empty_tuple_as_missing(
    sample_snapshot_path: Path, field: str, value: object, missing: bool
) -> None:
    """空元组等同缺失：`bars=()` 不代表"有 0 根 K 线"。"""
    engine_input = EngineInput(
        market=load_snapshot(sample_snapshot_path),
        **{field: value},  # type: ignore[arg-type]  # reason: 只验证缺失判定
    )

    assert (_value_of(engine_input, field) is None) is missing


@pytest.mark.parametrize(
    ("record", "decision", "status", "state_dir", "expected"),
    [
        (False, "TRADE", "APPROVE", None, ()),
        (True, "NO_TRADE", "APPROVE", "DIR", ("未成交，无需记账",)),
        (True, "TRADE", "REJECT", "DIR", ("闸门未放行（REJECT），不记账",)),
        (True, "TRADE", "NEED_CONFIRM", "DIR", ("闸门未放行（NEED_CONFIRM），不记账",)),
    ],
)
def test_record_gates_on_decision_and_gate_status(  # noqa: PLR0913, PLR0917  # reason: 参数化用例需逐维展示「是否记账/结论/闸门/目录」四件事
    tmp_path: Path,
    make_trade_plan: Any,
    record: bool,
    decision: str,
    status: GateStatus,
    state_dir: str | None,
    expected: tuple[str, ...],
) -> None:
    """不满足"有计划 + 闸门放行"就不记账，且必须说清原因。"""
    request = DecisionRequest(
        snapshot_path=tmp_path / "unused.json",
        state_dir=tmp_path if state_dir else None,
        record=record,
    )
    plan = make_trade_plan(decision=decision)
    gate = GateResult(status=status, reason="X", adjusted_plan=None)

    notes = _record_if_needed(request, _StubAdapter(), plan, gate, FIXED_NOW)

    assert notes == expected
    assert not (tmp_path / "trades.jsonl").exists()


VIEW = DecisionView(
    as_of="2025-12-10T20:30:00Z",
    symbol="BTCUSDT",
    decision="NO_TRADE",
    no_trade_reason="L5_ODDS_BELOW_THRESHOLD",
    entry_price=None,
    stop_loss=None,
    take_profit=None,
    position_size_pct=None,
    leverage=None,
    confidence=0.0,
    gate_status="APPROVE",
    gate_reason="APPROVED",
    data_gaps=("macro", "bars"),
    notes=("未成交，无需记账",),
)


def test_render_text_is_exact() -> None:
    """人读文本逐行钉死：文案漂移会让复盘记录对不上。"""
    expected = (
        "Structure_Sentinel 决策  BTCUSDT  as_of=2025-12-10T20:30:00Z\n"
        "结论      : NO_TRADE（L5_ODDS_BELOW_THRESHOLD）\n"
        "闸门      : APPROVE（APPROVED）\n"
        "置信度    : 0.00\n"
        "入场/止损/止盈: None / None / None\n"
        "仓位/杠杆 : None / None\n"
        "缺数据    : macro(L0 未生效)、bars(L6 未生效)\n"
        "备注      : 未成交，无需记账\n"
        "说明      : 本结论仅为结构判定，不构成买卖建议；纸交易不触网、不下单。"
    )

    assert render_text(VIEW) == expected


def test_render_text_lists_layers_when_reasoning_present() -> None:
    """卡 9-27：有逐层留痕时追加「逐层」行；早退层标未通过、后面的层标未评估。"""
    view = replace(
        VIEW,
        reasoning=(("layer_0_trend", "UP"), ("layer_5_alerts", "0")),
    )

    text = render_text(view)

    assert "逐层      : L0 趋势：上升趋势" in text
    assert "逐层      : L5 观察预警：观察预警 0 条" in text
    assert (
        "逐层      : L5 赔率比：未通过（L5_ODDS_BELOW_THRESHOLD：赔率低于门槛）" in text
    )
    assert "逐层      : L6 确认信号：—（未评估）" in text


def test_gap_layers_map_every_field_to_a_layer() -> None:
    """每个缺数据项都必须能映射到层号，否则「追到层」就是空话（卡 7-1 §4.4）。"""
    assert gap_layers(("macro", "state", "bars", "events", "capital")) == (
        "macro(L0 未生效)",
        "state(L0.5 未生效)",
        "bars(L6 未生效)",
        "events(L10 未生效)",
        "capital(L4 未生效)",
    )


def test_state_gap_is_covered_by_bars(sample_snapshot_path: Path) -> None:
    """有 bars 时 L0.5 自己会推导，不算缺 state（否则会误报一层不生效）。"""
    market = load_snapshot(sample_snapshot_path)

    with_bars = EngineInput(
        market=market,
        constraints=CRYPTO_CONSTRAINTS,
        bars=(object(),),  # type: ignore[arg-type]  # reason: 只验证 state 去重
    )

    assert "state" not in data_gaps(with_bars)
    assert "bars" not in data_gaps(with_bars)


def test_gaps_after_full_injection_are_empty(sample_snapshot_path: Path) -> None:
    """bars/macro/events/capital 全注入后 data_gaps 必须清空（卡 7-1 的核心目标）。"""
    market = load_snapshot(sample_snapshot_path)
    full = EngineInput(
        market=market,
        constraints=CRYPTO_CONSTRAINTS,
        bars=(object(),),  # type: ignore[arg-type]  # reason: 只验证缺口统计
        macro=MacroState(dxy=1.0, us10y_yield=4.0, real_yield=1.5, dxy_change_pct=0.5),
        events=(EventWindow(name="CPI", starts_at=START_ISO, ends_at=END_ISO),),
        capital=CapitalFlow(etf_flow=1.0),
        fragility=FragilityInput(compression_percentile=50.0),
    )

    assert data_gaps(full) == ()


def test_render_text_without_gaps_and_notes() -> None:
    """无缺数据、无备注时也要给出稳定输出（不能只剩一个空行）。"""
    bare = DecisionView(
        as_of="T",
        symbol="S",
        decision="TRADE",
        no_trade_reason=None,
        entry_price=1.0,
        stop_loss=2.0,
        take_profit=3.0,
        position_size_pct=0.01,
        leverage=1.0,
        confidence=0.5,
        gate_status="APPROVE",
        gate_reason="OK",
        data_gaps=(),
        notes=(),
    )

    text = render_text(bare)

    assert "缺数据    : （无）" in text
    assert "结论      : TRADE\n" in text


def test_render_json_is_exact() -> None:
    """JSON 结构逐键钉死（脚本依赖字段名）。"""
    payload = json.loads(render_json(VIEW))

    assert list(payload) == [
        "as_of",
        "symbol",
        "decision",
        "no_trade_reason",
        "entry_price",
        "stop_loss",
        "take_profit",
        "position_size_pct",
        "leverage",
        "confidence",
        "gate_status",
        "gate_reason",
        "data_gaps",
        "notes",
        "direction",
        "reasoning",
        "fragility",
        "flow",
    ]
    assert payload["data_gaps"] == ["macro", "bars"]
    assert payload["notes"] == ["未成交，无需记账"]
    assert payload["reasoning"] == []
    assert render_json(VIEW).startswith('{\n  "as_of": "2025-12-10T20:30:00Z",')


def test_render_json_is_byte_exact() -> None:
    """中文不转义 + 两格缩进：输出必须与 json.dumps 逐字节一致（回放 diff 依赖）。"""
    text = render_json(VIEW)

    assert text == json.dumps(asdict(VIEW), ensure_ascii=False, indent=2)
    assert "未成交，无需记账" in text


def test_decision_id_is_golden(make_trade_plan: Any) -> None:
    """指纹必须是稳定值：变了就等于历史交易记录对不上。"""
    plan = make_trade_plan(
        symbol="BTCUSDT",
        timestamp="2025-12-10T20:30:00Z",
        direction="SHORT",
        decision="TRADE",
        confidence=0.42,
        entry_price=48_400.0,
        stop_loss=49_500.0,
        take_profit=46_000.0,
        position_size_pct=0.03,
        leverage=2.0,
    )

    assert decision_id(plan) == "9ca175dc83546f60"


def test_file_mode_rejects_non_crypto(sample_snapshot_path: Path) -> None:
    """非加密品种的合约约束需 live 报价派生，file 模式必须报错而不是硬造。"""
    with pytest.raises(SnapshotValidationError) as error:
        build_engine_input(
            snapshot_path=sample_snapshot_path, source="file", instrument="gold"
        )

    assert error.value.field == "decision.instrument"
    assert error.value.detail == (
        "file 模式仅支持 btc/eth：该品种的合约约束需 live 报价派生"
    )


def test_defaults_are_file_mode_btc(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """默认参数必须等于 file + btc：不传参时不能悄悄走 live 分支（会触网）。"""

    def _boom(*args: object, **kwargs: object) -> object:
        raise AssertionError("file 模式不应构造适配器")

    monkeypatch.setattr("structure_sentinel.services.decision.adapter_for", _boom)

    engine_input = build_engine_input(snapshot_path=sample_snapshot_path)

    assert engine_input.market == load_snapshot(sample_snapshot_path)
    assert engine_input.constraints == CRYPTO_CONSTRAINTS
    assert engine_input.quality == DataQuality(sources=("snapshot",))


def test_live_mode_forwards_dependencies_to_adapter(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """live 模式注入的 api_key/transport/clock 必须原样交给 adapter_for。"""
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
    transport = _StubTransport()

    def _clock() -> datetime:
        return FIXED_NOW

    def _adapter_for(*args: object, **kwargs: object) -> _LiveAdapter:
        calls.append((args, kwargs))
        return _LiveAdapter(sample_snapshot_path)

    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for", _adapter_for
    )

    build_engine_input(
        snapshot_path=sample_snapshot_path,
        source="live",
        instrument="nvda",
        api_key="KEY",
        transport=transport,
        clock=_clock,
    )

    assert calls == [
        (("nvda",), {"api_key": "KEY", "transport": transport, "clock": _clock})
    ]

    calls.clear()
    build_engine_input(
        snapshot_path=sample_snapshot_path, source="live", instrument="btc"
    )

    assert calls == [(("btc",), {"api_key": None, "transport": None, "clock": utc_now})]


def test_non_crypto_live_returns_adapter_input_without_reading_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 8-12：非加密 live 直接返回适配器 EngineInput，不读/不混基准快照。"""
    adapter = _StockLiveAdapter()

    def _boom(**kwargs: object) -> MarketSnapshot:
        raise AssertionError("非加密 live 不应调用 collect_snapshot 读基准快照")

    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for",
        lambda *args, **kwargs: adapter,
    )
    monkeypatch.setattr("structure_sentinel.services.decision.collect_snapshot", _boom)

    result = build_engine_input(
        snapshot_path=tmp_path / "no-such-snapshot.json",
        source="live",
        instrument="nvda",
    )

    assert result is not adapter.result  # 卡 8-19：注入 PortfolioContext 后是新对象
    assert result.market is adapter.result.market
    assert result.market.event is None
    assert result.market.price == pytest.approx(135.79)
    assert result.capital == CapitalFlow(etf_flow=None, put_call_ratio=0.6095)
    assert result.portfolio == PortfolioContext(
        params=PortfolioParams(), state=PortfolioState()
    )


@pytest.mark.parametrize("source", ["file", "live"])
def test_snapshot_is_explicitly_read_as_file(
    sample_snapshot_path: Path,
    source: SourceMode,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """两路分支都必须显式传 source="file"：不能靠 collect_snapshot 的默认值兜底。"""
    calls: list[dict[str, object]] = []
    real = collect_snapshot

    def _spy(**kwargs: object) -> MarketSnapshot:
        calls.append(dict(kwargs))
        return real(**kwargs)  # type: ignore[arg-type]  # reason: 关键字透传

    monkeypatch.setattr("structure_sentinel.services.decision.collect_snapshot", _spy)
    if source == "live":
        monkeypatch.setattr(
            "structure_sentinel.services.decision.adapter_for",
            lambda *a, **k: _LiveAdapter(sample_snapshot_path),
        )

    build_engine_input(
        snapshot_path=sample_snapshot_path, source=source, instrument="btc"
    )

    assert calls == [{"snapshot_path": sample_snapshot_path, "source": "file"}]


def test_run_decision_returns_no_trade_with_reason(sample_snapshot_path: Path) -> None:
    """黄金样本的赔率不达标：引擎必须给 NO_TRADE + 层号原因，且闸门仍出结论。"""
    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert view.decision == "NO_TRADE"
    assert view.no_trade_reason == "L5_ODDS_BELOW_THRESHOLD"
    assert view.gate_status == "APPROVE"
    assert view.data_gaps == ("macro", "state", "bars", "events", "fragility")


@pytest.mark.parametrize(
    ("overrides", "same"),
    [
        ({}, True),
        ({"position_size_pct": 0.02}, False),
        ({"entry_price": 101.0}, False),
    ],
)
def test_decision_id_is_stable(
    make_trade_plan: Any, overrides: dict[str, Any], same: bool
) -> None:
    """同一份计划必须得到同一指纹；任一关键字段变化则指纹变化。"""
    base = make_trade_plan()
    other = make_trade_plan(**overrides)

    assert (decision_id(base) == decision_id(other)) is same


def test_record_is_idempotent(tmp_path: Path, make_trade_plan: Any) -> None:
    """同一决策重复记账只落一条：重复跑同一快照不应产生两条交易记录。"""
    request = DecisionRequest(
        snapshot_path=tmp_path / "unused.json", state_dir=tmp_path, record=True
    )
    adapter = adapter_for("btc")
    plan: TradePlan = make_trade_plan()

    first = _write_record(request, adapter, plan, APPROVED, FIXED_NOW)
    second = _write_record(request, adapter, plan, APPROVED, FIXED_NOW)

    assert first[0].startswith("已记账")
    assert second == ("已记账（重复）",)
    lines = (tmp_path / "trades.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    state = json.loads((tmp_path / "btc.json").read_text(encoding="utf-8"))
    assert state["trades_today"] == 1
    assert state["last_decision_id"] == decision_id(plan)


def test_no_trade_is_not_recorded(tmp_path: Path, sample_snapshot_path: Path) -> None:
    """NO_TRADE 不记账（否则日志会被"没做任何事"刷满）。"""
    view = run_decision(
        DecisionRequest(
            snapshot_path=sample_snapshot_path,
            state_dir=tmp_path,
            record=True,
            clock=lambda: FIXED_NOW,
        )
    )

    assert view.notes == ("未成交，无需记账",)
    assert not (tmp_path / "trades.jsonl").exists()


def test_record_without_state_dir_is_rejected() -> None:
    """要求记账却没给状态目录 → 报错（不许静默丢弃成交记录）。"""
    plan = TradePlan(
        symbol="BTCUSDT",
        timestamp="2025-12-10T20:30:00Z",
        direction="LONG",
        decision="TRADE",
        no_trade_reason=None,
        confidence=CONFIDENCE,
        entry_price=ENTRY,
        stop_loss=STOP,
        take_profit=TAKE_PROFIT,
        max_holding_deadline=None,
        position_size_pct=SIZE,
        leverage=LEVERAGE,
        order_type="LIMIT",
        reasoning={},
    )
    adapter = _StubAdapter()

    with pytest.raises(SnapshotValidationError) as error:
        _record_if_needed(
            DecisionRequest(snapshot_path=Path("unused.json"), record=True),
            adapter,
            plan,
            APPROVED,
            FIXED_NOW,
        )

    assert error.value.field == "decision.state_dir"
    assert error.value.detail == "记录交易必须提供状态目录"


def test_record_if_needed_writes_when_allowed(tmp_path: Path) -> None:
    """要求 + TRADE + APPROVE + 有目录 → 真正落账（走 _write_record 分支）。"""
    plan = TradePlan(
        symbol="BTCUSDT",
        timestamp="2025-12-10T20:30:00Z",
        direction="LONG",
        decision="TRADE",
        no_trade_reason=None,
        confidence=CONFIDENCE,
        entry_price=ENTRY,
        stop_loss=STOP,
        take_profit=TAKE_PROFIT,
        max_holding_deadline=None,
        position_size_pct=SIZE,
        leverage=LEVERAGE,
        order_type="LIMIT",
        reasoning={},
    )

    notes = _record_if_needed(
        DecisionRequest(
            snapshot_path=Path("unused.json"), state_dir=tmp_path, record=True
        ),
        _StubAdapter(),
        plan,
        APPROVED,
        FIXED_NOW,
    )

    assert notes[0].startswith("已记账：成交价")
    assert (tmp_path / "trades.jsonl").exists()


def test_live_rejected_without_writing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """实盘请求必须被拒绝（退出码 2），且不产生任何文件。"""
    code = main(
        [
            "--plan",
            "--live-trading",
            "--data-dir",
            str(tmp_path),
            "--snapshot",
            str(tmp_path / "unused.json"),
        ]
    )

    assert code == EXIT_INPUT_ERROR
    assert "卡 4-10" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_record_requires_data_dir(capsys: pytest.CaptureFixture[str]) -> None:
    """`--record` 缺 `--data-dir` 时必须在触网前被拦下。"""
    assert main(["--plan", "--record"]) == EXIT_INPUT_ERROR
    assert "--data-dir" in capsys.readouterr().err


def test_record_without_plan_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    """`--record` 单独使用没有意义（面板模式不产计划）。"""
    assert main(["--record", "--data-dir", "data/state"]) == EXIT_INPUT_ERROR
    assert "--plan" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ((), False),
        ((EventWindow("FOMC", "2025-12-10T20:00:00Z", "2025-12-10T21:00:00Z"),), True),
        ((EventWindow("FOMC", "2025-12-10T22:00:00Z", "2025-12-10T23:00:00Z"),), False),
        ((EventWindow("bad", "not-a-time", "also-bad"),), False),
        # 边界：恰好在窗口起点 / 终点都算命中（闭区间）
        ((EventWindow("E", "2025-12-10T20:30:00Z", "2025-12-10T21:00:00Z"),), True),
        ((EventWindow("E", "2025-12-10T20:00:00Z", "2025-12-10T20:30:00Z"),), True),
        ((EventWindow("E", "2025-12-10T19:30:00Z", "2025-12-10T20:29:59Z"),), False),
        # 起点可解析但终点不可解析 → 跳过该窗口，不影响其它窗口
        (
            (
                EventWindow("bad", "2025-12-10T20:00:00Z", "oops"),
                EventWindow("CPI", "2025-12-10T20:00:00Z", "2025-12-10T21:00:00Z"),
            ),
            True,
        ),
        ((EventWindow("empty", "", ""),), False),
    ],
)
def test_blackout_windows(events: tuple[EventWindow, ...], expected: bool) -> None:
    """黑名单窗口按闭区间判定；时间不可解析时按未命中处理（不崩）。"""
    assert _blackout(events, FIXED_NOW) is expected


def test_blackout_logs_unparseable_window(caplog: pytest.LogCaptureFixture) -> None:
    """时间不可解析必须留痕：整句文案 + 原样带上事件对象（审计能追到是哪条窗口）。"""
    bad = EventWindow("bad-window", "2025-12-10T20:00:00Z", "oops")

    with caplog.at_level(logging.WARNING, logger="structure_sentinel.app.decision"):
        assert _blackout((bad,), FIXED_NOW) is False

    assert [record.getMessage() for record in caplog.records] == [
        f"事件窗口时间不可解析，已跳过：{bad}"
    ]


def test_render_json_is_deterministic(sample_snapshot_path: Path) -> None:
    """JSON 渲染必须同输入两次调用字节相同（复盘可 diff）。"""
    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    assert render_json(view) == render_json(view)
    assert json.loads(render_json(view))["decision"] == view.decision


def test_render_text_lists_data_gaps(sample_snapshot_path: Path) -> None:
    """人读文本必须把缺数据摊开写，而不是只写"已完成"。"""
    view = run_decision(
        DecisionRequest(snapshot_path=sample_snapshot_path, clock=lambda: FIXED_NOW)
    )

    text = render_text(view)

    assert "缺数据" in text
    for gap in view.data_gaps:
        assert gap in text


def test_cli_plan_exits_zero(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--plan` 是成功路径（NO_TRADE 也返回 0）。"""
    code = main(["--plan", "--snapshot", str(sample_snapshot_path)])

    assert code == EXIT_OK
    assert "结论" in capsys.readouterr().out


def test_cli_plan_json_is_parseable(
    sample_snapshot_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--plan --format json` 必须输出可解析 JSON（供脚本消费）。"""
    code = main(["--plan", "--format", "json", "--snapshot", str(sample_snapshot_path)])

    assert code == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "BTCUSDT"
    assert payload["data_gaps"]


# —— 卡 6d：PR #2 云端审查整改 ——


def test_now_after_fetch_ordering(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """判断时间必须在取数之后读取：跨时段边界的取数不能拿旧时间判新数据。"""
    order: list[str] = []
    real_build = app_decision.build_engine_input

    def _build(**kwargs: object) -> EngineInput:
        order.append("fetch")
        return real_build(**kwargs)  # type: ignore[arg-type]  # reason: 关键字透传

    def _clock() -> datetime:
        order.append("clock")
        return FIXED_NOW

    def _pipeline(*args: object, **kwargs: object) -> TradePlan:
        order.append("pipeline")
        raise RuntimeError("stop-here")

    monkeypatch.setattr(app_decision, "build_engine_input", _build)
    monkeypatch.setattr(app_decision, "run_pipeline", _pipeline)

    with pytest.raises(RuntimeError):
        run_decision(DecisionRequest(snapshot_path=sample_snapshot_path, clock=_clock))

    assert order == ["fetch", "clock", "pipeline"]


def test_all_none_model_counts_as_gap(sample_snapshot_path: Path) -> None:
    """全字段为默认值的模型等于"没提供"：否则金属的空 CapitalFlow 会被漏报。

    卡 7-2：``capital`` 是**非加密品种**的 L4 口径，所以要显式按非加密判定；
    加密看的是 ``market.funding``（见 ``test_crypto_capital_gap_follows_market_funding``）。
    """
    market = load_snapshot(sample_snapshot_path)

    empty_capital = EngineInput(market=market, capital=CapitalFlow())
    filled_capital = EngineInput(market=market, capital=CapitalFlow(etf_flow=0.0))

    assert "capital" in data_gaps(empty_capital, asset_class="US_STOCK")
    assert "capital" not in data_gaps(filled_capital, asset_class="US_STOCK")
    assert "macro" in data_gaps(EngineInput(market=market, macro=MacroState()))


def test_crypto_capital_gap_follows_market_funding(sample_snapshot_path: Path) -> None:
    """加密的 L4 缺口看 ``market.funding``：没有 funding 才报 capital。"""
    with_funding = load_snapshot(sample_snapshot_path)
    without_funding = replace(with_funding, funding=None)

    assert "capital" not in data_gaps(EngineInput(market=with_funding))
    assert "capital" in data_gaps(EngineInput(market=without_funding))


def test_plan_out_rejected(
    sample_snapshot_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--plan --out` 不许静默忽略：计划模式不写快照，直接报错。"""
    target = tmp_path / "replay.json"

    code = main(
        ["--plan", "--snapshot", str(sample_snapshot_path), "--out", str(target)]
    )

    assert code == EXIT_INPUT_ERROR
    assert "--out" in capsys.readouterr().err
    assert not target.exists()


def test_no_duplicate_after_state_failure(tmp_path: Path, make_trade_plan: Any) -> None:
    """日志已写但状态未存（save_state 曾失败）时，重试只补登、不再追加日志。"""
    request = DecisionRequest(
        snapshot_path=tmp_path / "unused.json", state_dir=tmp_path, record=True
    )
    plan: TradePlan = make_trade_plan()
    fingerprint = decision_id(plan)
    trade_log.append(
        tmp_path,
        TradeRecord(
            recorded_at=FIXED_NOW.isoformat(),
            symbol=plan.symbol,
            decision=plan.decision,
            direction=plan.direction,
            position_size_pct=plan.position_size_pct,
            gate_reason="APPROVED",
            fill_price=plan.entry_price,
            decision_id=fingerprint,
        ),
    )

    notes = _write_record(request, _StubAdapter(), plan, APPROVED, FIXED_NOW)

    assert notes == ("已记账（补登）",)
    records = trade_log.load_all(tmp_path)
    assert len(records) == 1  # 没有重复追加
    state = json.loads((tmp_path / "btc.json").read_text(encoding="utf-8"))
    assert state["trades_today"] == 1
    assert state["last_decision_id"] == fingerprint


def test_legacy_log_without_decision_id_is_readable(tmp_path: Path) -> None:
    """旧 trades.jsonl（无 decision_id）必须仍可读，该字段按 None 处理。"""
    legacy = (
        '{"recorded_at": "2025-12-10T20:30:00+00:00", "symbol": "BTCUSDT", '
        '"decision": "TRADE", "direction": "SHORT", "position_size_pct": 0.01, '
        '"gate_reason": "APPROVED", "fill_price": 100.0}\n'
    )
    (tmp_path / "trades.jsonl").write_text(legacy, encoding="utf-8")

    records = trade_log.load_all(tmp_path)

    assert len(records) == 1
    assert records[0].decision_id is None


# --- 卡 8-19：L11 组合层接线（build_engine_input 注入 PortfolioContext） ---


def test_portfolio_context_uses_repo_params_and_empty_state(
    sample_snapshot_path: Path,
) -> None:
    """未给 state_dir：参数来自 data/portfolio.json（=默认值）、状态为空态（不读文件）。"""
    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="file", instrument="btc"
    )

    assert engine_input.portfolio is not None
    assert engine_input.portfolio.params == PortfolioParams()
    assert engine_input.portfolio.state == PortfolioState()


def test_state_dir_portfolio_state_is_loaded(
    tmp_path: Path, sample_snapshot_path: Path
) -> None:
    """`<state_dir>/portfolio.json` 的持仓/相关组/归零标记必须被读进 EngineInput.portfolio。"""
    state = PortfolioState(
        open_risks=(("BTCUSDT", 0.05),),
        correlation_group={"BTCUSDT": "crypto"},
        correlation_zero=True,
    )
    state_store.save_portfolio_state(tmp_path, state)

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path,
        source="file",
        instrument="btc",
        state_dir=tmp_path,
    )

    assert engine_input.portfolio is not None
    assert engine_input.portfolio.state == state


def test_state_dir_without_portfolio_file_is_empty_state(
    tmp_path: Path, sample_snapshot_path: Path
) -> None:
    """state_dir 存在但没有 portfolio.json → 空态（既有 load_portfolio_state 语义）。"""
    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path,
        source="file",
        instrument="btc",
        state_dir=tmp_path,
    )

    assert engine_input.portfolio is not None
    assert engine_input.portfolio.state == PortfolioState()


def test_adapter_supplied_portfolio_is_not_overridden(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """适配器自带 portfolio（非 None）时保留其对象，不被默认上下文覆盖（D3）。"""
    supplied = PortfolioContext(params=PortfolioParams(max_total_risk_pct=9.0))
    stub_input = EngineInput(
        market=load_snapshot(sample_snapshot_path),
        constraints=CRYPTO_CONSTRAINTS,
        portfolio=supplied,
    )

    class _Adapter:
        params = get_params("btc")

        def fetch_engine_input(self) -> EngineInput:
            return stub_input

    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for", lambda *a, **k: _Adapter()
    )

    result = build_engine_input(
        snapshot_path=sample_snapshot_path, source="live", instrument="btc"
    )

    assert result.portfolio is supplied


def test_live_merge_injects_portfolio_when_adapter_gives_none(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """加密 live 的 merge 分支：适配器没给 portfolio → 仍要注入默认上下文。"""
    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for",
        lambda *a, **k: _LiveAdapter(sample_snapshot_path),
    )

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="live", instrument="btc"
    )

    assert engine_input.portfolio == PortfolioContext(
        params=PortfolioParams(), state=PortfolioState()
    )


def test_bad_portfolio_params_is_reported(
    tmp_path: Path,
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """参数文件缺失 → 结构化 SnapshotValidationError（不静默回落默认值，D1）。"""
    monkeypatch.setattr(state_store, "DEFAULT_PORTFOLIO_PARAMS", tmp_path / "nope.json")

    with pytest.raises(SnapshotValidationError) as error:
        build_engine_input(
            snapshot_path=sample_snapshot_path, source="file", instrument="btc"
        )

    assert error.value.field == "portfolio.path"


def test_portfolio_params_are_read_from_the_file(
    tmp_path: Path, sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """参数必须来自 `data/portfolio.json` 而不是直接用默认值（改文件 → 读数跟着变）。"""
    params_path = tmp_path / "portfolio.json"
    params_path.write_text(
        json.dumps(
            {
                "max_total_risk_pct": 0.11,
                "max_single_instrument_pct": 0.1,
                "max_correlated_pct": 0.15,
                "correlation_zero_multiplier": 0.5,
                "max_open_positions": 4,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(state_store, "DEFAULT_PORTFOLIO_PARAMS", params_path)

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path, source="file", instrument="btc"
    )

    assert engine_input.portfolio is not None
    assert engine_input.portfolio.params.max_total_risk_pct == pytest.approx(0.11)


def test_non_crypto_live_loads_portfolio_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """非加密 live 分支：`<state_dir>/portfolio.json` 也要进 `EngineInput.portfolio.state`。"""
    state = PortfolioState(open_risks=(("NVDA", 0.05),))
    state_store.save_portfolio_state(tmp_path, state)
    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for",
        lambda *a, **k: _StockLiveAdapter(),
    )

    result = build_engine_input(
        snapshot_path=tmp_path / "no-such-snapshot.json",
        source="live",
        instrument="nvda",
        state_dir=tmp_path,
    )

    assert result.portfolio is not None
    assert result.portfolio.state == state


def test_live_merge_loads_portfolio_state(
    tmp_path: Path, sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """加密 live 合并分支：`state_dir` 同样要传给组合上下文（不能被 None 顶掉）。"""
    state = PortfolioState(open_risks=(("BTCUSDT", 0.04),), correlation_zero=True)
    state_store.save_portfolio_state(tmp_path, state)
    monkeypatch.setattr(
        "structure_sentinel.services.decision.adapter_for",
        lambda *a, **k: _LiveAdapter(sample_snapshot_path),
    )

    engine_input = build_engine_input(
        snapshot_path=sample_snapshot_path,
        source="live",
        instrument="btc",
        state_dir=tmp_path,
    )

    assert engine_input.portfolio is not None
    assert engine_input.portfolio.state == state


def test_run_decision_forwards_state_dir_to_builder(
    sample_snapshot_path: Path,
    tmp_path: Path,
    make_trade_plan: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """卡 8-19：`DecisionRequest.state_dir` 必须原样交给 `build_engine_input`（L11 状态靠它）。"""
    plan = _distinct_plan(make_trade_plan)
    captured: list[dict[str, object]] = []

    def _builder(**kwargs: object) -> EngineInput:
        captured.append(dict(kwargs))
        return EngineInput(
            market=load_snapshot(sample_snapshot_path),
            constraints=CRYPTO_CONSTRAINTS,
        )

    monkeypatch.setattr(app_decision, "adapter_for", lambda *a, **k: _StubAdapter())
    monkeypatch.setattr(app_decision, "build_engine_input", _builder)
    monkeypatch.setattr(app_decision, "run_pipeline", lambda *a, **k: plan)
    monkeypatch.setattr(app_decision, "evaluate_gate", lambda *a, **k: APPROVED)

    run_decision(
        DecisionRequest(
            snapshot_path=sample_snapshot_path,
            state_dir=tmp_path,
            clock=lambda: FIXED_NOW,
        )
    )

    assert captured[0]["state_dir"] == tmp_path
