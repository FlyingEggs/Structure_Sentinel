"""统计原语：ACF 手算、卡方近似边界、有效样本数、置换检验确定性。"""

from __future__ import annotations

import random

import pytest

from structure_sentinel.backtest.audit.stats import (
    acf,
    chi2_sf,
    ljung_box,
    mean,
    n_eff,
    permutation_pvalue,
    sign_shuffled_means,
    variance,
)

# 手算样本：[1, -0.5, 0.5, 1]，均值 0.5，离差 [0.5, -1, 0, 0.5]，平方和 1.5
# lag1 乘积和 = 0.5*(-1) + (-1)*0 + 0*0.5 = -0.5 → acf1 = -1/3
HAND = (1.0, -0.5, 0.5, 1.0)
HAND_ACF1 = -1.0 / 3.0
CHI2_DF10_95 = 18.307
NORMAL_95_P = 0.05
SIGNIFICANT_P = 0.01
TIES_EXPECTED = 3.0
NEAR_ZERO_MEAN = 0.02
SMALL_SAMPLE_N = 3.0
TOL = 1e-6


def test_mean_and_variance() -> None:
    assert mean((1.0, 3.0)) == pytest.approx(2.0)
    assert variance((1.0, 3.0)) == pytest.approx(1.0)
    assert variance((5.0,)) == 0.0


def test_acf_matches_hand_calculation() -> None:
    """ACF 必须等于手算值（分母用 n，与常见实现一致）。"""
    assert acf(HAND, 2)[0] == pytest.approx(HAND_ACF1, abs=TOL)


@pytest.mark.parametrize("length", [0, 1])
def test_acf_needs_two_points(length: int) -> None:
    """样本不足返回空元组，不抛异常。"""
    assert acf((1.0,) * length, 3) == ()


@pytest.mark.parametrize(("length", "expected"), [(0, 0.0), (1, 0.0)])
def test_variance_small_samples(length: int, expected: float) -> None:
    """样本不足时方差按 0（不产生 NaN）。"""
    assert variance((1.0,) * length) == expected


def test_acf_constant_series_is_zero() -> None:
    """常数序列没有方差，自相关按 0 处理（不产生 NaN）。"""
    assert acf((2.0, 2.0, 2.0, 2.0), 2) == (0.0, 0.0)


def test_chi2_sf_matches_known_critical_value() -> None:
    """卡方 df=10 的 95% 临界值 18.307 对应尾概率 ≈0.05（近似误差 <2%）。"""
    assert chi2_sf(CHI2_DF10_95, 10) == pytest.approx(NORMAL_95_P, abs=0.002)


@pytest.mark.parametrize(("x", "df"), [(0.0, 5), (10.0, 0), (-1.0, 3)])
def test_chi2_sf_degenerate_inputs(x: float, df: int) -> None:
    """非正统计量/非正自由度一律返回 1.0（不显著）。"""
    assert chi2_sf(x, df) == 1.0


def test_ljung_box_white_noise_is_not_significant() -> None:
    """白噪声不应被判自相关。"""
    generator = random.Random(0)
    values = [generator.gauss(0.0, 1.0) for _ in range(80)]

    _, pvalue = ljung_box(values)

    assert pvalue > NORMAL_95_P


def test_ljung_box_strong_autocorrelation_is_significant() -> None:
    """强自相关序列必须被判出来（否则"独立样本"就是幻觉）。"""
    values = [1.0] * 40 + [2.0] * 40

    _, pvalue = ljung_box(values)

    assert pvalue < SIGNIFICANT_P


def test_ljung_box_small_sample_is_not_significant() -> None:
    """样本 <20 直接返回 p=1（不评估）。"""
    assert ljung_box([1.0, 2.0, 3.0]) == (0.0, 1.0)


def test_n_eff_iid_is_close_to_n() -> None:
    generator = random.Random(1)
    values = [generator.gauss(0.0, 1.0) for _ in range(60)]

    assert n_eff(values) == pytest.approx(60.0, rel=0.2)


def test_n_eff_drops_for_ar1_series() -> None:
    """AR(1) φ=0.8：有效样本显著小于 n。"""
    generator = random.Random(2)
    values: list[float] = [0.0]
    for _ in range(199):
        values.append(0.8 * values[-1] + generator.gauss(0.0, 0.5))

    assert n_eff(values) < len(values) / 2


def test_mean_rejects_empty_sequence() -> None:
    """空序列不能返回 0（会把"没数据"伪装成"零收益"）。"""
    with pytest.raises(ValueError, match="序列为空"):
        mean(())


def test_acf_rejects_non_positive_max_lag() -> None:
    """max_lag < 1 返回空元组（不做无意义计算）。"""
    assert acf(HAND, 0) == ()


def test_n_eff_returns_n_when_correction_is_non_positive() -> None:
    """负自相关把修正项压到 <1 时，有效样本按 n 处理（不放大信息量）。"""
    values = [1.0, -1.0] * 30

    assert n_eff(values) == float(len(values))


def test_ljung_box_accepts_zero_max_lag() -> None:
    """max_lag=0 时没有相关项 → 视为不显著（不抛异常）。"""
    values = [float(index % 3) for index in range(40)]

    assert ljung_box(values, max_lag=0) == (0.0, 1.0)


def test_n_eff_small_sample_returns_n() -> None:
    assert n_eff([1.0, 2.0, 3.0]) == SMALL_SAMPLE_N


def test_permutation_pvalue_counts_ties() -> None:
    """p = (1 + #{null >= observed}) / (1 + N)：等于也算命中。

    null=(0.1, 0.5, 0.6)、observed=0.5 → 命中 2 个 → (1+2)/(1+3) = 0.75
    """
    assert permutation_pvalue(0.5, (0.1, 0.5, 0.6)) == pytest.approx(
        TIES_EXPECTED / 4.0
    )


def test_permutation_pvalue_needs_samples() -> None:
    with pytest.raises(ValueError, match="零分布为空"):
        permutation_pvalue(1.0, ())


def test_sign_shuffle_is_deterministic_and_centered() -> None:
    """同一 seed 必须给出同一零分布；均值应接近 0。"""
    values = [0.02, -0.01, 0.03, -0.02, 0.01, 0.04]

    first = sign_shuffled_means(values, n_shuffles=50, seed=7)
    second = sign_shuffled_means(values, n_shuffles=50, seed=7)

    assert first == second
    assert abs(mean(first)) < NEAR_ZERO_MEAN


def test_sign_shuffle_rejects_zero_shuffles() -> None:
    with pytest.raises(ValueError, match="置换次数必须为正"):
        sign_shuffled_means([0.1], n_shuffles=0, seed=0)
