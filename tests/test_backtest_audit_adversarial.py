"""对抗性测试：作弊必被抓、诚实不误杀。

四类作弊（卡 4-12 §5）：
1. same-bar 成交（成交时点作弊）→ FAIL/P0
2. 低频字段按 bar 复用（信息膨胀）→ FAIL/P0
3. 样本外偷偷重拟合（参数哈希不一致）→ FAIL/P0
4. 收益高度自相关却声称样本充足 → 必须被抓出来（AUTOCORRELATED + N_eff）；
   **但不判 FAIL**：自相关是"证据不足"，不是作弊证据，判死会误杀真短线策略。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from structure_sentinel.backtest.audit import AuditInput, audit, net_total, returns_of
from structure_sentinel.backtest.audit.randomized import check_randomized_control
from structure_sentinel.backtest.audit.types import AuditReport, SectionResult
from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.models.contracts import (
    BacktestResult,
    CostModel,
    Manifest,
    TradeOutcome,
)

BACKTEST_ID = "a" * 64
PARAMS_HASH = "b" * 64
BAR_SECONDS = 300.0
GOOD_RETURNS = tuple(0.01 + index * 1e-6 for index in range(30))
DECLARED = CostModel(spread_bps=2.0, commission_bps=4.0, declared=True)


def _outcome(net: float, index: int) -> TradeOutcome:
    return TradeOutcome(
        symbol="BTCUSDT",
        direction="SHORT",
        entry_time=f"2026-01-01T{index % 24:02d}:00:00+00:00",
        entry_price=100.0,
        exit_time=f"2026-01-02T{index % 24:02d}:00:00+00:00",
        exit_price=96.0,
        stop_loss=102.0,
        take_profit=96.0,
        size_pct=0.1,
        gross_return=net,
        net_return=net,
        exit_reason="TARGET",
        holding_days=1.0,
    )


def _result(returns: Sequence[float]) -> BacktestResult:
    outcomes = tuple(_outcome(value, index) for index, value in enumerate(returns))
    return BacktestResult(
        outcomes=outcomes,
        metrics=summarize(outcomes),
        manifest=Manifest(
            backtest_id=BACKTEST_ID,
            data_hash="c" * 64,
            params_hash=PARAMS_HASH,
            thresholds_hash="d" * 64,
            engine_version="e" * 64,
        ),
        bars=len(returns) + 10,
    )


def _honest_input(**overrides: object) -> AuditInput:
    base = AuditInput(
        result=_result(GOOD_RETURNS),
        fields={"cvd": tuple(float(index) for index in range(30))},
        cost_model=DECLARED,
        costs_verified_against="broker_report",
    )
    return replace(base, **overrides)  # type: ignore[arg-type]  # reason: 测试辅助按名覆盖字段


def test_honest_backtest_is_not_killed() -> None:
    """诚实样本（下一根成交、成本已核验、无信息膨胀）不得出现 P0。"""
    report = audit(_honest_input())

    assert report.verdict in {"PASS", "CONDITIONAL PASS"}
    assert all(item.severity != "P0" for item in report.issues)


def test_same_bar_fill_cheat_is_fail() -> None:
    """① same-bar 成交把收益放大 1.8 倍 → FAIL/P0。"""
    honest = _result(GOOD_RETURNS)
    cheat = _result(tuple(value * 1.8 for value in GOOD_RETURNS))

    report = audit(_honest_input(optimistic=cheat))

    assert report.verdict == "FAIL"
    assert "FILL_TIMING_DEPENDENT" in {item.code for item in report.issues}
    assert net_total(cheat) > net_total(honest)


def test_period_expansion_cheat_is_fail() -> None:
    """② 日频 ETF 流向被按 5 分钟 bar 复用 → FAIL/P0。"""
    report = audit(_honest_input(fields={"etf_flow": tuple([1.0] * 40)}))

    assert report.verdict == "FAIL"
    assert "PERIOD_EXPANSION" in {item.code for item in report.issues}


def test_hidden_refit_cheat_is_fail() -> None:
    """③ 样本外换了参数 → FAIL/P0（隐藏重拟合）。"""
    report = audit(
        _honest_input(
            out_of_sample=_result(GOOD_RETURNS),
            params_hash_in=PARAMS_HASH,
            params_hash_out="z" * 64,
        )
    )

    assert report.verdict == "FAIL"
    assert "PARAM_PROVENANCE" in {item.code for item in report.issues}


def test_autocorrelated_returns_are_flagged_but_not_killed() -> None:
    """④ 阶梯状收益：必须报 AUTOCORRELATED 且 N_eff 明显小于 n，但不判 FAIL。"""
    returns = tuple([0.01] * 20 + [0.02] * 20)

    report = audit(_honest_input(result=_result(returns)))

    section = next(item for item in report.sections if item.name == "independence")
    assert section.verdict == "AUTOCORRELATED"
    assert section.metrics["n_eff"] < len(returns)
    assert report.verdict != "FAIL"


def test_undeclared_costs_never_pass() -> None:
    """未声明成本 → 至少 CONDITIONAL PASS，绝不 PASS。"""
    report = audit(_honest_input(cost_model=CostModel()))

    assert report.verdict == "CONDITIONAL PASS"
    assert "COSTS_NOT_VERIFIED" in {item.code for item in report.issues}


def test_missing_optional_evidence_is_not_verified() -> None:
    """缺对照回测 / 缺字段 / 缺 OOS 时，对应小节必须是 NOT VERIFIED 而不是 PASS。"""
    report = audit(AuditInput(result=_result(GOOD_RETURNS), cost_model=DECLARED))

    unassessed = {item.name for item in report.sections if not item.assessed}
    assert {"fill_timing", "lookahead", "period_expansion", "oos"} <= unassessed


def test_no_trades_is_insufficient() -> None:
    """一笔没成交 → INSUFFICIENT（不是"零风险完美策略"）。"""
    report = audit(
        AuditInput(result=_result(())),
    )

    assert report.verdict == "INSUFFICIENT"


def test_returns_of_ignores_open_trades() -> None:
    """未平仓成交不计入审计样本。"""
    open_trade = replace(_outcome(0.5, 0), exit_price=None, exit_time=None)
    result = _result(GOOD_RETURNS)
    padded = replace(result, outcomes=(*result.outcomes, open_trade))

    assert len(returns_of(padded)) == len(GOOD_RETURNS)


def test_deterministic_with_same_seed() -> None:
    """同一 seed 两次审计结论一致（随机化对照可复现）。"""
    first = audit(_honest_input(seed=11))
    second = audit(_honest_input(seed=11))

    assert first.verdict == second.verdict
    assert [item.metrics for item in first.sections] == [
        item.metrics for item in second.sections
    ]


def _section_of(report: AuditReport, name: str) -> SectionResult:
    return next(item for item in report.sections if item.name == name)


def test_report_carries_backtest_id() -> None:
    """审计报告必须带上被审回测的 id（否则报表无法溯源）。"""
    report = audit(_honest_input())

    assert report.backtest_id == BACKTEST_ID


def test_honest_input_verifies_costs_and_records_source() -> None:
    """costs_verified_against 必须传进成本闸门（否则会被降级成 DECLARED）。"""
    report = audit(_honest_input())

    costs = _section_of(report, "costs")
    assert costs.verdict == "VERIFIED"
    assert costs.warnings == ("成本已按 broker_report 核验",)


def test_lagged_run_is_forwarded_to_lookahead() -> None:
    """对照回测必须真的传进 lookahead 检验（不能拿 None 顶替）。"""
    lagged = _result(GOOD_RETURNS)

    report = audit(_honest_input(lagged=lagged))

    section = _section_of(report, "lookahead")
    total = net_total(_result(GOOD_RETURNS))
    assert section.verdict == "STABLE"
    assert section.metrics == {
        "baseline": total,
        "lagged": total,
        "retention": 1.0,
    }
    assert section.assessed is True


def test_optimistic_run_is_forwarded_to_fill_timing() -> None:
    """同 bar 对照同样要传进 fill_timing（缺省时才标 NOT VERIFIED）。"""
    optimistic = _result(GOOD_RETURNS)

    report = audit(_honest_input(optimistic=optimistic))

    section = _section_of(report, "fill_timing")
    total = net_total(_result(GOOD_RETURNS))
    assert section.verdict == "PASS"
    assert section.metrics == {
        "baseline": total,
        "optimistic": total,
        "ratio": 1.0,
    }


def test_missing_controls_record_baseline_metrics() -> None:
    """缺对照回测时，指标里仍要留下基准值（不能整块丢失或变 None）。"""
    report = audit(_honest_input())
    total = net_total(_result(GOOD_RETURNS))

    for name, key in (("fill_timing", "baseline"), ("lookahead", "baseline")):
        section = _section_of(report, name)
        assert section.assessed is False
        assert section.metrics == {key: total}


def test_expansion_confirmation_is_forwarded() -> None:
    """expansion_confirmed 必须传进周期膨胀检验（否则 P3 结论会变回 P0）。"""
    report = audit(
        _honest_input(
            fields={"etf_flow": tuple([1.0] * 40)},
            expansion_confirmed="shifted",
        )
    )

    section = _section_of(report, "period_expansion")
    assert section.verdict == "SUSPECT_RESOLVED"
    assert [item.severity for item in section.issues] == ["P3"]
    assert [item.code for item in section.issues] == ["PERIOD_EXPANSION_CONFIRMED"]


def test_seed_is_forwarded_to_randomized_control() -> None:
    """seed 必须传进随机化对照（否则同一份输入每次跑出不同 p 值）。"""
    returns = tuple(0.02 if index % 3 == 0 else -0.012 for index in range(30))
    expected = {
        seed: check_randomized_control(returns, seed=seed).metrics["pvalue"]
        for seed in (1, 2, 3)
    }
    assert len(set(expected.values())) == len(expected)

    for seed, pvalue in expected.items():
        report = audit(_honest_input(result=_result(returns), seed=seed))
        section = _section_of(report, "randomized_control")
        assert section.metrics["pvalue"] == pvalue
