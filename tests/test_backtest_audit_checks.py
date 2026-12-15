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
from structure_sentinel.backtest.audit.stats import ljung_box, mean
from structure_sentinel.backtest.audit.types import SectionResult, issue
from structure_sentinel.models.contracts import CostModel

BASELINE = 1.0
BAR_SECONDS = 300.0
MIN_TRADES = 25
SIGNIFICANCE_LEVEL = 0.05
COSTS_MODEL = CostModel(
    spread_bps=1.0,
    slippage_bps=2.0,
    commission_bps=3.0,
    financing_bps_per_day=4.0,
    declared=True,
)
COSTS_METRICS = {
    "spread_bps": 1.0,
    "slippage_bps": 2.0,
    "commission_bps": 3.0,
    "financing_bps_per_day": 4.0,
}
FLAT_COSTS_METRICS = {
    "spread_bps": 0.0,
    "slippage_bps": 0.0,
    "commission_bps": 0.0,
    "financing_bps_per_day": 0.0,
}
EXPANSION_BARS = 30
EXACT_THRESHOLD_BARS = 24
EXPANSION_HOURS = 2.5
EXACT_THRESHOLD_HOURS = 2.0
WEAK_POSITIVES = 16
RUN_LENGTH = 2
WEAK_RETURNS = tuple(
    0.05 if index < WEAK_POSITIVES else -0.05 * 3 / 4 for index in range(30)
)
NO_EDGE_RETURNS = tuple(0.02 if index % 3 == 0 else -0.012 for index in range(30))
BEATS_RETURNS = tuple(0.004 if index % 4 else -0.003 for index in range(30))
STEP_RETURNS = tuple([0.01] * 10 + [0.02] * 10)
WEAK_PVALUE = 9.0 / 51.0
NO_EDGE_PVALUE = 36.0 / 51.0
BEATS_PVALUE = 1.0 / 51.0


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


# —— 契约级断言：整份 SectionResult 逐字/逐键相等 ——


def test_costs_verified_section_is_exact() -> None:
    assert check_costs(COSTS_MODEL, verified_against="broker_report") == SectionResult(
        name="costs",
        verdict="VERIFIED",
        metrics=COSTS_METRICS,
        warnings=("成本已按 broker_report 核验",),
    )


def test_costs_declared_section_is_exact() -> None:
    assert check_costs(COSTS_MODEL) == SectionResult(
        name="costs",
        verdict="DECLARED",
        metrics=COSTS_METRICS,
        issues=(
            issue(
                "COSTS_DECLARED_ONLY", "P2", "成本已声明但未与真实成交核对，仍可能低估"
            ),
        ),
    )


def test_costs_unverified_section_is_exact() -> None:
    assert check_costs(CostModel()) == SectionResult(
        name="costs",
        verdict="NOT VERIFIED",
        metrics=FLAT_COSTS_METRICS,
        issues=(
            issue(
                "COSTS_NOT_VERIFIED", "P1", "成本未声明：零成本不等于零摩擦，结论不可信"
            ),
        ),
        assessed=False,
    )


def test_longest_constant_run_ignores_wraparound() -> None:
    """首尾相同不算连续（不能把末尾接到开头）。"""
    assert longest_constant_run((1.0, 2.0, 1.0)) == 1


def test_longest_constant_run_restarts_after_break() -> None:
    """断点之后的连续段重新从 1 开始计数。"""
    assert longest_constant_run((1.0, 1.0, 2.0, 2.0)) == RUN_LENGTH


def test_period_expansion_insufficient_section_is_exact() -> None:
    assert check_period_expansion({}, bar_seconds=BAR_SECONDS) == SectionResult(
        name="period_expansion",
        verdict="INSUFFICIENT",
        warnings=("没有提供低频字段序列，无法判断信息膨胀",),
        assessed=False,
    )


def test_period_expansion_pass_section_is_exact() -> None:
    fields = {"cvd": tuple(float(index) for index in range(EXPANSION_BARS))}

    assert check_period_expansion(fields, bar_seconds=BAR_SECONDS) == SectionResult(
        name="period_expansion", verdict="PASS", metrics={}
    )


def test_period_expansion_suspect_section_is_exact() -> None:
    fields = {"etf_flow": tuple([1.0] * EXPANSION_BARS)}

    assert check_period_expansion(fields, bar_seconds=BAR_SECONDS) == SectionResult(
        name="period_expansion",
        verdict="SUSPECT",
        metrics={"etf_flow": EXPANSION_HOURS},
        issues=(
            issue(
                "PERIOD_EXPANSION",
                "P0",
                "低频字段在逐 bar 上长时间不变，构成信息膨胀：etf_flow 2.5h",
            ),
        ),
    )


def test_period_expansion_resolved_section_is_exact() -> None:
    fields = {"etf_flow": tuple([1.0] * EXPANSION_BARS)}

    resolved = check_period_expansion(
        fields, bar_seconds=BAR_SECONDS, confirmed="shifted"
    )

    assert resolved == SectionResult(
        name="period_expansion",
        verdict="SUSPECT_RESOLVED",
        metrics={"etf_flow": EXPANSION_HOURS},
        issues=(
            issue(
                "PERIOD_EXPANSION_CONFIRMED",
                "P3",
                "低频字段被按 bar 复用但已声明语义（shifted）：etf_flow 2.5h",
            ),
        ),
    )


def test_period_expansion_threshold_is_inclusive() -> None:
    """24 根 5 分钟 bar = 2.0h 已达阈值（含等号）。"""
    fields = {"etf_flow": tuple([1.0] * EXACT_THRESHOLD_BARS)}

    section = check_period_expansion(fields, bar_seconds=BAR_SECONDS)

    assert section.verdict == "SUSPECT"
    assert section.metrics == {"etf_flow": EXACT_THRESHOLD_HOURS}


def test_period_expansion_lists_every_offender_sorted() -> None:
    """多个字段同时膨胀时：指标逐键给出、说明按字段名排序并用「、」连接。"""
    fields = {
        "etf_flow": tuple([1.0] * EXPANSION_BARS),
        "cvd": tuple([1.0] * EXPANSION_BARS),
    }

    section = check_period_expansion(fields, bar_seconds=BAR_SECONDS)

    assert section == SectionResult(
        name="period_expansion",
        verdict="SUSPECT",
        metrics={"etf_flow": EXPANSION_HOURS, "cvd": EXPANSION_HOURS},
        issues=(
            issue(
                "PERIOD_EXPANSION",
                "P0",
                "低频字段在逐 bar 上长时间不变，构成信息膨胀：cvd 2.5h、etf_flow 2.5h",
            ),
        ),
    )


def test_fill_timing_missing_control_section_is_exact() -> None:
    assert check_fill_timing(BASELINE, None) == SectionResult(
        name="fill_timing",
        verdict="INSUFFICIENT",
        metrics={"baseline": BASELINE},
        warnings=("没有同 bar 成交的对照回测，成交时点未核验",),
        assessed=False,
    )


def test_fill_timing_zero_baseline_section_is_exact() -> None:
    assert check_fill_timing(0.0, 0.5) == SectionResult(
        name="fill_timing",
        verdict="INSUFFICIENT",
        metrics={"baseline": 0.0, "optimistic": 0.5},
        warnings=("基准收益非正，无法判断成交时点是否贡献收益",),
        assessed=False,
    )


def test_fill_timing_pass_section_is_exact() -> None:
    assert check_fill_timing(1.0, 0.9) == SectionResult(
        name="fill_timing",
        verdict="PASS",
        metrics={"baseline": 1.0, "optimistic": 0.9, "ratio": 0.9},
    )


def test_fill_timing_fail_section_is_exact() -> None:
    """ratio 正好 1.5 就算 FAIL（阈值含等号）。"""
    assert check_fill_timing(2.0, 3.0) == SectionResult(
        name="fill_timing",
        verdict="FAIL",
        metrics={"baseline": 2.0, "optimistic": 3.0, "ratio": 1.5},
        issues=(
            issue(
                "FILL_TIMING_DEPENDENT",
                "P0",
                "同 bar 成交把收益放大到 1.50 倍，成交时点假设不可信",
            ),
        ),
    )


def test_fill_timing_sensitive_section_is_exact() -> None:
    """ratio 正好 1.2 就算 SENSITIVE（阈值含等号）。"""
    assert check_fill_timing(5.0, 6.0) == SectionResult(
        name="fill_timing",
        verdict="SENSITIVE",
        metrics={"baseline": 5.0, "optimistic": 6.0, "ratio": 1.2},
        issues=(
            issue(
                "FILL_TIMING_SENSITIVE",
                "P2",
                "同 bar 成交把收益放大到 1.20 倍，需人工确认成交假设",
            ),
        ),
    )


def test_lookahead_missing_control_section_is_exact() -> None:
    assert check_lookahead(BASELINE, None) == SectionResult(
        name="lookahead",
        verdict="INSUFFICIENT",
        metrics={"baseline": BASELINE},
        warnings=("没有输入右移 1 根的对照回测，未来函数未核验",),
        assessed=False,
    )


def test_lookahead_zero_baseline_section_is_exact() -> None:
    """baseline=0 也算"非正"，不能拿 0 当分母。"""
    assert check_lookahead(0.0, 0.5) == SectionResult(
        name="lookahead",
        verdict="INSUFFICIENT",
        metrics={"baseline": 0.0, "lagged": 0.5},
        warnings=("基准收益非正，无法判断是否依赖未来信息",),
        assessed=False,
    )


def test_lookahead_stable_section_is_exact() -> None:
    """retention 正好 0.7 算稳定（阈值含等号）。"""
    assert check_lookahead(2.0, 1.4) == SectionResult(
        name="lookahead",
        verdict="STABLE",
        metrics={"baseline": 2.0, "lagged": 1.4, "retention": 0.7},
    )


def test_lookahead_lag_dependent_section_is_exact() -> None:
    """retention 正好 0.5 还不到崩塌（严格小于 0.5 才标"（崩塌）"）。"""
    assert check_lookahead(2.0, 1.0) == SectionResult(
        name="lookahead",
        verdict="LAG_DEPENDENT",
        metrics={"baseline": 2.0, "lagged": 1.0, "retention": 0.5},
        issues=(
            issue(
                "LAG_DEPENDENCE",
                "P1",
                "信号右移 1 根后仅保留 50.00% 的收益，需复核信号构造与时序",
            ),
        ),
    )


def test_lookahead_collapse_section_is_exact() -> None:
    """retention < 0.5 才加"（崩塌）"字样。"""
    assert check_lookahead(2.0, 0.2) == SectionResult(
        name="lookahead",
        verdict="LAG_DEPENDENT",
        metrics={"baseline": 2.0, "lagged": 0.2, "retention": 0.1},
        issues=(
            issue(
                "LAG_DEPENDENCE",
                "P1",
                "信号右移 1 根后仅保留 10.00% 的收益（崩塌），需复核信号构造与时序",
            ),
        ),
    )


def test_independence_insufficient_section_is_exact() -> None:
    assert check_independence((0.01,) * 5) == SectionResult(
        name="independence",
        verdict="INSUFFICIENT",
        metrics={"n": 5.0},
        warnings=("交易样本 5 笔 < 20，独立性不可评估",),
        assessed=False,
    )


def test_independence_evaluates_exactly_min_trades() -> None:
    """n=20 正好达到门槛，必须真的评估（不能因为 <= 判成样本不足）。"""
    section = check_independence(STEP_RETURNS)

    assert section.assessed is True
    assert section.verdict == "AUTOCORRELATED"
    assert set(section.metrics) == {"n", "q", "pvalue", "n_eff"}


def test_independence_autocorrelated_section_is_exact() -> None:
    returns = tuple([0.01] * 20 + [0.02] * 20)

    section = check_independence(returns)

    assert section.name == "independence"
    assert section.verdict == "AUTOCORRELATED"
    assert set(section.metrics) == {"n", "q", "pvalue", "n_eff"}
    assert section.warnings == (
        "收益自相关（p="
        f"{section.metrics['pvalue']:.3f}）：40 笔交易的有效样本仅约 "
        f"{section.metrics['n_eff']:.1f}",
    )


def test_independence_independent_section_is_exact() -> None:
    generator = random.Random(0)
    returns = tuple(generator.gauss(0.001, 0.01) for _ in range(60))
    assert ljung_box(returns)[1] > SIGNIFICANCE_LEVEL

    section = check_independence(returns)

    assert section == SectionResult(
        name="independence",
        verdict="INDEPENDENT",
        metrics={
            "n": 60.0,
            "q": section.metrics["q"],
            "pvalue": section.metrics["pvalue"],
            "n_eff": section.metrics["n_eff"],
        },
    )


def test_randomized_control_insufficient_section_is_exact() -> None:
    assert check_randomized_control((0.1,) * 5) == SectionResult(
        name="randomized_control",
        verdict="INSUFFICIENT",
        warnings=("交易样本不足，随机化对照不可评估",),
        assessed=False,
    )


def test_randomized_control_default_seed_is_zero() -> None:
    """不传 seed 与传 seed=0 必须同一条零分布。"""
    assert check_randomized_control(
        NO_EDGE_RETURNS, n_shuffles=50
    ) == check_randomized_control(NO_EDGE_RETURNS, seed=0, n_shuffles=50)


def test_randomized_control_evaluates_exactly_min_trades() -> None:
    """n=20 正好达到门槛（不能因为 <= 判成样本不足）。"""
    returns = NO_EDGE_RETURNS[:20]

    section = check_randomized_control(returns, seed=0, n_shuffles=50)

    assert section.assessed is True
    assert section.verdict in {
        "BEATS_SHUFFLED_NULL",
        "WEAK_VS_SHUFFLED_NULL",
        "NO_EDGE_VS_SHUFFLED_NULL",
    }


def test_randomized_control_beats_section_is_exact() -> None:
    section = check_randomized_control(BEATS_RETURNS, seed=0, n_shuffles=50)

    assert section == SectionResult(
        name="randomized_control",
        verdict="BEATS_SHUFFLED_NULL",
        metrics={
            "observed_mean": mean(BEATS_RETURNS),
            "pvalue": BEATS_PVALUE,
            "shuffles": 50.0,
        },
    )


def test_randomized_control_weak_section_is_exact() -> None:
    section = check_randomized_control(WEAK_RETURNS, seed=0, n_shuffles=50)

    assert section == SectionResult(
        name="randomized_control",
        verdict="WEAK_VS_SHUFFLED_NULL",
        metrics={
            "observed_mean": mean(WEAK_RETURNS),
            "pvalue": WEAK_PVALUE,
            "shuffles": 50.0,
        },
        warnings=("随机化对照未通过（p=0.176）：平均收益可能只是方向噪声",),
    )


def test_randomized_control_no_edge_section_is_exact() -> None:
    section = check_randomized_control(NO_EDGE_RETURNS, seed=0, n_shuffles=50)

    assert section == SectionResult(
        name="randomized_control",
        verdict="NO_EDGE_VS_SHUFFLED_NULL",
        metrics={
            "observed_mean": mean(NO_EDGE_RETURNS),
            "pvalue": NO_EDGE_PVALUE,
            "shuffles": 50.0,
        },
        warnings=("随机化对照未通过（p=0.706）：平均收益可能只是方向噪声",),
    )


def test_oos_missing_out_sample_section_is_exact() -> None:
    assert check_oos(BASELINE, None) == SectionResult(
        name="oos",
        verdict="INSUFFICIENT",
        metrics={"in_sample": BASELINE},
        warnings=("没有样本外结果，OOS 未经核验",),
        assessed=False,
    )


def test_oos_zero_in_sample_section_is_exact() -> None:
    assert check_oos(0.0, 0.5) == SectionResult(
        name="oos",
        verdict="INSUFFICIENT",
        metrics={"in_sample": 0.0, "out_sample": 0.5},
        warnings=("样本内收益非正，衰减率无意义",),
        assessed=False,
    )


def test_oos_hidden_refit_section_is_exact() -> None:
    section = check_oos(1.0, 0.9, params_hash_in="aaa", params_hash_out="bbb")

    assert section == SectionResult(
        name="oos",
        verdict="STABLE",
        metrics={"in_sample": 1.0, "out_sample": 0.9, "retention": 0.9},
        issues=(
            issue(
                "PARAM_PROVENANCE",
                "P0",
                "样本外使用了不同参数（哈希不一致），属于隐藏重拟合",
            ),
        ),
    )


@pytest.mark.parametrize(
    ("params_hash_in", "params_hash_out"),
    [("aaa", None), (None, "bbb"), (None, None)],
)
def test_oos_partial_hash_is_not_a_provenance_issue(
    params_hash_in: str | None, params_hash_out: str | None
) -> None:
    """只有一侧哈希时不能凭空判"隐藏重拟合"（两侧都有且不同才算）。"""
    section = check_oos(
        1.0, 0.9, params_hash_in=params_hash_in, params_hash_out=params_hash_out
    )

    assert section.issues == ()
    assert section.verdict == "STABLE"


def test_oos_weak_section_is_exact() -> None:
    """retention 正好 0.2 是 WEAK 而不是 COLLAPSE（严格小于 0.2 才崩塌）。"""
    assert check_oos(5.0, 1.0) == SectionResult(
        name="oos",
        verdict="OOS_WEAK",
        metrics={"in_sample": 5.0, "out_sample": 1.0, "retention": 0.2},
        issues=(issue("OOS_WEAK", "P2", "样本外保留 20.00% 的收益，需关注过拟合"),),
    )


def test_oos_collapse_section_is_exact() -> None:
    assert check_oos(5.0, 0.5) == SectionResult(
        name="oos",
        verdict="OOS_COLLAPSE",
        metrics={"in_sample": 5.0, "out_sample": 0.5, "retention": 0.1},
        issues=(issue("OOS_COLLAPSE", "P1", "样本外只保留 10.00% 的收益，泛化性不足"),),
    )


def test_oos_stable_at_boundary_section_is_exact() -> None:
    """retention 正好 0.5 算 STABLE（不触发 WEAK）。"""
    assert check_oos(2.0, 1.0) == SectionResult(
        name="oos",
        verdict="STABLE",
        metrics={"in_sample": 2.0, "out_sample": 1.0, "retention": 0.5},
    )


def test_oos_zero_in_sample_keeps_provenance_issue() -> None:
    """样本内非正时仍要报出参数哈希不一致（不能顺手把 P0 吞掉）。"""
    section = check_oos(0.0, 0.5, params_hash_in="aaa", params_hash_out="bbb")

    assert section == SectionResult(
        name="oos",
        verdict="INSUFFICIENT",
        metrics={"in_sample": 0.0, "out_sample": 0.5},
        issues=(
            issue(
                "PARAM_PROVENANCE",
                "P0",
                "样本外使用了不同参数（哈希不一致），属于隐藏重拟合",
            ),
        ),
        warnings=("样本内收益非正，衰减率无意义",),
        assessed=False,
    )
