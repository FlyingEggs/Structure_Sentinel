"""各检验的口径与边界：成交时点 / 未来函数 / 周期膨胀 / 随机化 / 独立性 / OOS / 成本。"""

from __future__ import annotations

import random

import pytest

from structure_sentinel.backtest.audit.costs import check_costs
from structure_sentinel.backtest.audit.expansion import (
    check_period_expansion,
    longest_constant_run,
)
from structure_sentinel.backtest.audit.fill_timing import check_fill_timing
from structure_sentinel.backtest.audit.independence import check_independence
from structure_sentinel.backtest.audit.lookahead import check_lookahead
from structure_sentinel.backtest.audit.oos import check_oos
from structure_sentinel.backtest.audit.randomized import check_randomized_control
from structure_sentinel.backtest.audit.stats import ljung_box
from structure_sentinel.models.contracts import CostModel

BASELINE = 1.0
BAR_SECONDS = 300.0
MIN_TRADES = 25
SIGNIFICANCE_LEVEL = 0.05


# —— 成交时点 ——


@pytest.mark.parametrize(
    ("optimistic", "expected"),
    [(0.9, "PASS"), (1.3, "SENSITIVE"), (1.6, "FAIL")],
)
def test_fill_timing_ratios(optimistic: float, expected: str) -> None:
    """同 bar 成交把收益放大到 1.5 倍以上才算硬伤。"""
    assert check_fill_timing(BASELINE, optimistic).verdict == expected


def test_fill_timing_flags_p0_only_when_failing() -> None:
    """P0 只出现在 FAIL；SENSITIVE 只给 P2。"""
    assert [item.severity for item in check_fill_timing(BASELINE, 1.6).issues] == ["P0"]
    assert [item.severity for item in check_fill_timing(BASELINE, 1.3).issues] == ["P2"]


def test_fill_timing_without_positive_baseline_is_insufficient() -> None:
    """基准不赚钱就谈不上"夸大"，标 NOT VERIFIED。"""
    section = check_fill_timing(0.0, 0.5)

    assert section.verdict == "INSUFFICIENT"
    assert section.assessed is False


def test_fill_timing_without_control_run_is_not_verified() -> None:
    """没有同 bar 对照回测时必须是 NOT VERIFIED，不能拿基准值顶替成 PASS。"""
    section = check_fill_timing(BASELINE, None)

    assert section.verdict == "INSUFFICIENT"
    assert section.assessed is False


def test_lookahead_without_control_run_is_not_verified() -> None:
    """没有 lag 对照回测时同样 NOT VERIFIED。"""
    section = check_lookahead(BASELINE, None)

    assert section.verdict == "INSUFFICIENT"
    assert section.assessed is False


# —— 未来函数 ——


@pytest.mark.parametrize(
    ("lagged", "expected"),
    [(0.9, "STABLE"), (0.6, "LAG_DEPENDENT"), (0.1, "LAG_DEPENDENT")],
)
def test_lookahead_retention(lagged: float, expected: str) -> None:
    """滞后后保留 ≥70% 算稳定；否则只判 P1（短线策略天然如此）。"""
    assert check_lookahead(BASELINE, lagged).verdict == expected


def test_lookahead_is_never_p0() -> None:
    """lag 崩塌只给 P1，绝不自动判死（避免误杀真短线策略）。"""
    severities = {item.severity for item in check_lookahead(BASELINE, 0.01).issues}

    assert severities == {"P1"}


def test_lookahead_without_positive_baseline_is_insufficient() -> None:
    assert check_lookahead(-1.0, 0.5).assessed is False


# —— 周期膨胀 ——


@pytest.mark.parametrize(
    ("values", "expected"),
    [((1.0, 1.0, 2.0), 2), ((), 0), ((1.0, 2.0, 3.0), 1)],
)
def test_longest_constant_run(values: tuple[float, ...], expected: int) -> None:
    assert longest_constant_run(values) == expected


def test_expansion_detects_reused_low_frequency_field() -> None:
    """30 根 5 分钟 bar 上 ETF 流向不变 = 2.5 小时 → 信息膨胀 P0。"""
    fields = {"etf_flow": tuple([1.0] * 30)}

    section = check_period_expansion(fields, bar_seconds=BAR_SECONDS)

    assert section.verdict == "SUSPECT"
    assert [item.severity for item in section.issues] == ["P0"]


def test_expansion_accepts_confirmed_semantics() -> None:
    """显式确认过语义 → 降为 P3，而不是继续 P0。"""
    section = check_period_expansion(
        {"etf_flow": tuple([1.0] * 30)},
        bar_seconds=BAR_SECONDS,
        confirmed="shifted",
    )

    assert section.verdict == "SUSPECT_RESOLVED"
    assert [item.severity for item in section.issues] == ["P3"]


def test_expansion_passes_for_fresh_field() -> None:
    """逐 bar 变化的字段（每根都不同）应通过。"""
    fields = {"cvd": tuple(float(index) for index in range(30))}

    assert check_period_expansion(fields, bar_seconds=BAR_SECONDS).verdict == "PASS"


def test_expansion_without_fields_is_not_verified() -> None:
    assert check_period_expansion({}, bar_seconds=BAR_SECONDS).assessed is False


# —— 随机化对照 ——


def test_randomized_control_detects_clear_edge() -> None:
    """全正收益应显著优于符号置换零分布。"""
    returns = tuple(0.01 + index * 1e-6 for index in range(MIN_TRADES))

    section = check_randomized_control(returns, seed=0, n_shuffles=100)

    assert section.verdict == "BEATS_SHUFFLED_NULL"


def test_randomized_control_is_deterministic() -> None:
    """同一 seed 两次调用结论与指标一致。"""
    returns = tuple(0.01 if index % 2 else -0.009 for index in range(MIN_TRADES))

    first = check_randomized_control(returns, seed=3, n_shuffles=50)
    second = check_randomized_control(returns, seed=3, n_shuffles=50)

    assert first.metrics == second.metrics
    assert first.verdict == second.verdict


def test_randomized_control_needs_enough_trades() -> None:
    assert check_randomized_control((0.1,) * 5).assessed is False


# —— 独立性 ——


def test_independence_flags_autocorrelated_returns() -> None:
    """阶梯状收益高度自相关 → 警告并给出 N_eff。"""
    returns = tuple([0.01] * 20 + [0.02] * 20)

    section = check_independence(returns)

    assert section.verdict == "AUTOCORRELATED"
    assert section.metrics["n_eff"] <= len(returns)


def test_independence_accepts_iid_returns() -> None:
    """i.i.d. 收益应判 INDEPENDENT（不误报）。

    先断言"这组样本确实不显著"，否则下面的断言语义就变味了（防样本漂移）。
    """
    generator = random.Random(0)
    returns = tuple(generator.gauss(0.001, 0.01) for _ in range(60))

    assert ljung_box(returns)[1] > SIGNIFICANCE_LEVEL
    section = check_independence(returns)

    assert section.verdict == "INDEPENDENT"
    assert section.metrics["n_eff"] > len(returns) / 2


def test_independence_small_sample_is_insufficient() -> None:
    assert check_independence((0.01,) * 5).assessed is False


# —— 样本外 ——


def test_oos_detects_hidden_refit() -> None:
    """样本内外参数哈希不同 → P0（隐藏重拟合），比"变差"严重得多。"""
    section = check_oos(1.0, 0.9, params_hash_in="aaa", params_hash_out="bbb")

    assert "PARAM_PROVENANCE" in {item.code for item in section.issues}
    assert [item.severity for item in section.issues] == ["P0"]


@pytest.mark.parametrize(
    ("out_sample", "expected"),
    [(0.9, "STABLE"), (0.3, "OOS_WEAK"), (0.05, "OOS_COLLAPSE")],
)
def test_oos_retention(out_sample: float, expected: str) -> None:
    """样本外保留率越低越可疑（P2 / P1）。"""
    section = check_oos(BASELINE, out_sample, params_hash_in="x", params_hash_out="x")

    assert section.verdict == expected


def test_oos_missing_out_sample_is_not_verified() -> None:
    section = check_oos(BASELINE, None)

    assert section.assessed is False
    assert section.verdict == "INSUFFICIENT"


def test_oos_without_positive_in_sample_is_insufficient() -> None:
    assert check_oos(0.0, 0.5).assessed is False


# —— 成本 ——


@pytest.mark.parametrize(
    ("model", "verified", "expected"),
    [
        (CostModel(declared=True), "broker_report", "VERIFIED"),
        (CostModel(declared=True), None, "DECLARED"),
        (CostModel(), None, "NOT VERIFIED"),
    ],
)
def test_costs_three_states(
    model: CostModel, verified: str | None, expected: str
) -> None:
    """三态：已核验 / 仅声明 / 未声明；后者绝不算通过。"""
    assert check_costs(model, verified_against=verified).verdict == expected


def test_undeclared_costs_blocks_pass() -> None:
    """未声明成本 → P1（会把整体判成 CONDITIONAL PASS，而不是 PASS）。"""
    severities = {item.severity for item in check_costs(CostModel()).issues}

    assert severities == {"P1"}
