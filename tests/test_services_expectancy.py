"""卡 9-27：`services/expectancy.py` —— 参考模型（盈亏比 / 胜率 / 期望 / Kelly，纯函数）。"""

from __future__ import annotations

import math

import pytest

from structure_sentinel.services import expectancy as ex

ENTRY = 140.0
STOP = 132.0
TARGET = 152.0


def test_reward_risk_is_target_over_stop_distance() -> None:
    assert ex.reward_risk(ENTRY, STOP, TARGET) == pytest.approx(1.5)


def test_reward_risk_accepts_small_positive_entry() -> None:
    """单价 < 1 的标的（低价币 / 分币）不能被「entry <= 1」这类门槛误杀。"""
    assert ex.reward_risk(0.5, 0.4, 0.6) == pytest.approx(1.0)


def test_geometric_win_rate_accepts_prices_below_one() -> None:
    expected = math.log(0.5 / 0.4) / math.log(0.6 / 0.4)

    assert ex.geometric_win_rate(0.5, 0.4, 0.6, "LONG") == pytest.approx(expected)


@pytest.mark.parametrize(
    ("entry", "stop", "target"),
    [
        (None, STOP, TARGET),
        (ENTRY, None, TARGET),
        (ENTRY, STOP, None),
        (0.0, STOP, TARGET),
        (-1.0, STOP, TARGET),
        (ENTRY, ENTRY, TARGET),
    ],
)
def test_reward_risk_returns_none_when_unusable(
    entry: float | None, stop: float | None, target: float | None
) -> None:
    assert ex.reward_risk(entry, stop, target) is None


@pytest.mark.parametrize(
    ("rr", "expected"),
    [(1.5, 0.4), (1.0, 0.5), (3.0, 0.25), (2.0, 1.0 / 3.0)],
)
def test_breakeven_win_rate(rr: float, expected: float) -> None:
    assert ex.breakeven_win_rate(rr) == pytest.approx(expected)


@pytest.mark.parametrize("rr", [None, 0.0, -1.0])
def test_breakeven_win_rate_rejects_non_positive(rr: float | None) -> None:
    assert ex.breakeven_win_rate(rr) is None


def test_geometric_win_rate_long_side() -> None:
    expected = math.log(ENTRY / STOP) / math.log(TARGET / STOP)

    assert ex.geometric_win_rate(ENTRY, STOP, TARGET, "LONG") == pytest.approx(expected)


def test_geometric_win_rate_short_side_mirrors_long() -> None:
    # SHORT 镜像：止损 146（上）、目标 128（下）、入场 140 → 与 LONG 版同一组「距离比」
    expected = math.log(140.0 / 128.0) / math.log(146.0 / 128.0)

    assert ex.geometric_win_rate(140.0, 146.0, 128.0, "SHORT") == pytest.approx(
        expected
    )


@pytest.mark.parametrize(
    ("entry", "stop", "target", "direction"),
    [
        (None, STOP, TARGET, "LONG"),
        (ENTRY, None, TARGET, "LONG"),
        (ENTRY, STOP, None, "LONG"),
        (0.0, STOP, TARGET, "LONG"),
        (0.0, -5.0, 5.0, "LONG"),
        (0.0, 5.0, -5.0, "SHORT"),
        (ENTRY, -1.0, TARGET, "LONG"),
        (ENTRY, 0.0, TARGET, "LONG"),
        (ENTRY, STOP, 0.0, "LONG"),
        (ENTRY, 146.0, 0.0, "SHORT"),
        (ENTRY, TARGET, STOP, "LONG"),
        (ENTRY, 140.0, 152.0, "LONG"),
        (ENTRY, 132.0, 140.0, "LONG"),
        (ENTRY, 140.0, 128.0, "SHORT"),
        (ENTRY, 146.0, 140.0, "SHORT"),
        (ENTRY, STOP, TARGET, "SHORT"),
        (ENTRY, STOP, TARGET, "NONE"),
        (ENTRY, STOP, TARGET, "-"),
    ],
)
def test_geometric_win_rate_rejects_bad_inputs(
    entry: float | None,
    stop: float | None,
    target: float | None,
    direction: str,
) -> None:
    assert ex.geometric_win_rate(entry, stop, target, direction) is None


def test_expectancy_r_math() -> None:
    assert ex.expectancy_r(0.5, 2.0) == pytest.approx(0.5)


@pytest.mark.parametrize(("win_rate", "rr"), [(None, 2.0), (0.5, None), (None, None)])
def test_expectancy_r_requires_inputs(win_rate: float | None, rr: float | None) -> None:
    assert ex.expectancy_r(win_rate, rr) is None


def test_expectancy_pct_math() -> None:
    # p=0.4，风险 5%、目标 10% → 0.4×10 − 0.6×5 = 1.0
    assert ex.expectancy_pct(0.4, 5.0, 10.0) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("win_rate", "risk_pct", "reward_pct"),
    [(None, 5.0, 10.0), (0.4, None, 10.0), (0.4, 5.0, None)],
)
def test_expectancy_pct_requires_inputs(
    win_rate: float | None, risk_pct: float | None, reward_pct: float | None
) -> None:
    assert ex.expectancy_pct(win_rate, risk_pct, reward_pct) is None


@pytest.mark.parametrize(
    ("win_rate", "rr", "expected"),
    [
        (0.5, 2.0, 0.25),
        (0.4, 1.5, 0.0),
        (0.2, 1.0, 0.0),
        (0.99, 10.0, 0.989),
        (1.0, 10.0, 1.0),
        (1.5, 10.0, 1.0),
    ],
)
def test_kelly_fraction_clamps_to_unit_interval(
    win_rate: float, rr: float, expected: float
) -> None:
    assert ex.kelly_fraction(win_rate, rr) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("win_rate", "rr"), [(None, 1.5), (0.5, None), (0.5, 0.0), (0.5, -1.0)]
)
def test_kelly_fraction_requires_positive_edge(
    win_rate: float | None, rr: float | None
) -> None:
    assert ex.kelly_fraction(win_rate, rr) is None


def test_model_setup_combines_every_field() -> None:
    win = math.log(ENTRY / STOP) / math.log(TARGET / STOP)
    model = ex.model_setup(ENTRY, STOP, TARGET, "LONG", risk_pct=5.0, reward_pct=10.0)

    assert model.reward_risk == pytest.approx(1.5)
    assert model.breakeven_win_rate == pytest.approx(0.4)
    assert model.win_rate == pytest.approx(win)
    assert model.risk_probability == pytest.approx(1.0 - win)
    assert model.expectancy_r == pytest.approx(win * 1.5 - (1.0 - win))
    assert model.expectancy_pct == pytest.approx(win * 10.0 - (1.0 - win) * 5.0)
    assert model.kelly_fraction == pytest.approx(max(0.0, win - (1.0 - win) / 1.5))


def test_model_setup_without_prices_is_empty() -> None:
    assert ex.model_setup(None, None, None, "-") == ex.SetupModel()


def test_model_setup_without_direction_keeps_reward_risk_only() -> None:
    model = ex.model_setup(ENTRY, STOP, TARGET, "-")

    assert model.reward_risk == pytest.approx(1.5)
    assert model.breakeven_win_rate == pytest.approx(0.4)
    assert model.win_rate is None
    assert model.risk_probability is None
    assert model.expectancy_r is None
    assert model.expectancy_pct is None
    assert model.kelly_fraction is None


def test_model_disclaimer_states_assumptions() -> None:
    assert "不是胜率预测" in ex.MODEL_DISCLAIMER
    assert "零漂移" in ex.MODEL_DISCLAIMER
